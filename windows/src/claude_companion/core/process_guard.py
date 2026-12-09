"""Process inspection and tunnel health guard for Claude Desktop isolation.

Uses Win32 Toolhelp snapshots for near-zero-cost PID discovery and falls back to
CIM only when a new Claude.exe PID appears or periodic re-verification is due.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .claude_code_guard import is_claude_code_cli_path, is_claude_desktop_process

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    """Win32 PROCESSENTRY32W layout for Toolhelp process enumeration."""

    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


@dataclass(frozen=True)
class ClaudeProcessSnapshot:
    """Snapshot of running Claude Desktop vs Claude Code CLI processes and proxy flags."""

    all_pids: frozenset[int]
    desktop_pids: tuple[int, ...] = ()
    main_pids: tuple[int, ...] = ()
    unproxied_main_pids: tuple[int, ...] = ()
    code_cli_pids: tuple[int, ...] = ()
    exe_paths: tuple[str, ...] = ()

    @property
    def is_running(self) -> bool:
        return bool(self.desktop_pids)

    @property
    def has_unproxied_main(self) -> bool:
        return bool(self.unproxied_main_pids)


def list_process_pids(image_name: str = "claude.exe") -> frozenset[int]:
    """Enumerate PIDs matching image_name via Win32 Toolhelp without spawning subprocesses."""
    target = image_name.strip().lower()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return frozenset()

    pids: set[int] = set()
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            return frozenset()
        while True:
            if str(entry.szExeFile).lower() == target:
                pids.add(int(entry.th32ProcessID))
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snap)
    return frozenset(pids)


def inspect_claude_processes(local_port: int) -> ClaudeProcessSnapshot:
    """Inspect command lines and executable paths of running Claude.exe processes."""
    pids = list_process_pids("claude.exe")
    if not pids:
        return ClaudeProcessSnapshot(all_pids=frozenset())

    ps_cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name = 'claude.exe'\" | "
        "Select-Object ProcessId, ExecutablePath, CommandLine | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        raw = res.stdout.strip()
        if not raw:
            return ClaudeProcessSnapshot(all_pids=pids)
        parsed = json.loads(raw)
    except Exception:
        return ClaudeProcessSnapshot(all_pids=pids)

    rows = parsed if isinstance(parsed, list) else [parsed]
    expected_flag = f"--proxy-server=http://127.0.0.1:{local_port}".lower()
    desktop_pids: list[int] = []
    main_pids: list[int] = []
    unproxied: list[int] = []
    code_cli_pids: list[int] = []
    exe_paths: list[str] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        pid = int(row.get("ProcessId") or 0)
        cmd = str(row.get("CommandLine") or "")
        exe = str(row.get("ExecutablePath") or "").strip()
        if exe and exe not in exe_paths:
            exe_paths.append(exe)

        # Separate Claude Code CLI (claude-code\...\claude.exe) from Electron Desktop app
        if is_claude_code_cli_path(exe, cmd):
            if pid:
                code_cli_pids.append(pid)
            continue

        if not is_claude_desktop_process(exe, cmd):
            continue

        if pid:
            desktop_pids.append(pid)

        cmd_low = cmd.lower()
        # Chromium child processes always carry --type= (renderer, gpu-process, utility, crashpad-handler)
        if "--type=" in cmd_low or "--utility-sub-type=" in cmd_low:
            continue

        if pid:
            main_pids.append(pid)
            if expected_flag not in cmd_low:
                unproxied.append(pid)

    return ClaudeProcessSnapshot(
        all_pids=pids,
        desktop_pids=tuple(desktop_pids),
        main_pids=tuple(main_pids),
        unproxied_main_pids=tuple(unproxied),
        code_cli_pids=tuple(code_cli_pids),
        exe_paths=tuple(exe_paths),
    )


def is_local_proxy_listening(local_port: int, timeout: float = 0.6) -> bool:
    """Return True if local loopback proxy port accepts TCP connections."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex(("127.0.0.1", local_port)) == 0
    except OSError:
        return False


def paths_match(path_a: str, path_b: str) -> bool:
    """Compare Windows filesystem paths safely case-insensitively."""
    if not path_a or not path_b:
        return False
    try:
        return str(Path(path_a)).lower() == str(Path(path_b)).lower()
    except Exception:
        return path_a.strip().lower() == path_b.strip().lower()
