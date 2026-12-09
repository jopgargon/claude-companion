"""POSIX process inspection and tunnel health guard for Claude.app on macOS."""

from __future__ import annotations

import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .claude_code_guard import is_claude_code_cli_path, is_claude_desktop_process


@dataclass(frozen=True)
class ClaudeProcessSnapshot:
    """Snapshot of running Claude.app vs Claude Code CLI processes on macOS."""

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


def _query_ps_rows() -> list[tuple[int, str, str]]:
    """Return (pid, comm, full_args) rows mentioning claude via fast POSIX ps."""
    try:
        res = subprocess.run(
            ["/bin/ps", "-axo", "pid=,comm=,args="],
            capture_output=True,
            text=True,
            timeout=4,
        )
    except Exception:
        return []

    rows: list[tuple[int, str, str]] = []
    for raw_line in res.stdout.splitlines():
        line = raw_line.strip()
        if not line or "claude" not in line.lower():
            continue
        if "claudecompanion" in line.lower() or "claude_companion" in line.lower():
            continue
        parts = line.split(None, 2)
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        pid = int(parts[0])
        comm = parts[1]
        args = parts[2] if len(parts) > 2 else comm
        if is_claude_desktop_process(comm, args) or is_claude_code_cli_path(comm, args):
            rows.append((pid, comm, args))
    return rows


def list_process_pids(_image_name: str = "Claude") -> frozenset[int]:
    """Enumerate PIDs belonging to Claude.app or Claude Code CLI."""
    return frozenset(pid for pid, _, _ in _query_ps_rows())


def inspect_claude_processes(local_port: int) -> ClaudeProcessSnapshot:
    """Inspect command lines of running Claude.app and Claude Code processes."""
    rows = _query_ps_rows()
    if not rows:
        return ClaudeProcessSnapshot(all_pids=frozenset())

    expected_flag = f"--proxy-server=http://127.0.0.1:{local_port}".lower()
    all_pids: set[int] = set()
    desktop_pids: list[int] = []
    main_pids: list[int] = []
    unproxied: list[int] = []
    code_cli_pids: list[int] = []
    exe_paths: list[str] = []

    for pid, comm, args in rows:
        all_pids.add(pid)
        if comm and comm not in exe_paths:
            exe_paths.append(comm)

        if is_claude_code_cli_path(comm, args):
            code_cli_pids.append(pid)
            continue

        if not is_claude_desktop_process(comm, args):
            continue

        desktop_pids.append(pid)
        args_low = args.lower()

        # Electron helper processes (Claude Helper (Renderer/GPU/Alerts)) carry --type= or Contents/Frameworks
        if (
            "--type=" in args_low
            or "--utility-sub-type=" in args_low
            or ".app/contents/frameworks/" in args_low
            or "crashpad_handler" in args_low
        ):
            continue

        main_pids.append(pid)
        if expected_flag not in args_low:
            unproxied.append(pid)

    return ClaudeProcessSnapshot(
        all_pids=frozenset(all_pids),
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
    if not path_a or not path_b:
        return False
    try:
        return str(Path(path_a).resolve()) == str(Path(path_b).resolve())
    except Exception:
        return path_a.strip() == path_b.strip()
