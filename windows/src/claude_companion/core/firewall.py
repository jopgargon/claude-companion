"""Windows Firewall Kill-Switch + hosts-file home-browser shield for Claude Desktop."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .claude_code_guard import find_claude_code_binaries
from .process_guard import paths_match

RULE_GROUP = "ClaudeProxyGuard_KillSwitch"
RULE_PREFIX = "ClaudeProxyGuard_Block_"

NON_LOOPBACK_IPV4 = "'0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255'"
NON_LOOPBACK_IPV6 = "'0000::-0000::0','0000::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff'"

HOSTS_MARKER_BEGIN = "# BEGIN ClaudeProxyGuard"
HOSTS_MARKER_END = "# END ClaudeProxyGuard"

# Blocked system-wide when no proxy is used (prevents Windows AppX background updates and direct leaks)
SHIELDED_HOSTS = (
    "claude.ai",
    "www.claude.ai",
    "api.claude.ai",
    "a.claude.ai",
    "accounts.anthropic.com",
    "api.anthropic.com",
    "downloads.claude.ai",
    "statsig.anthropic.com",
    "a-api.anthropic.com",
    "console.anthropic.com",
    "portal.anthropic.com",
    "claude.com",
    "www.claude.com",
    "auth.claude.com",
    "releases.claude.com",
)


@dataclass(frozen=True)
class FirewallStatus:
    enabled: bool
    rule_count: int
    hosts_shield: bool
    package_sid: str
    claude_exe: str
    stale_exe_rule: bool = False
    stale_code_rule: bool = False
    hosts_outdated: bool = False
    error: str = ""

    @property
    def rules_need_refresh(self) -> bool:
        return self.stale_exe_rule or self.stale_code_rule or self.hosts_outdated


def _read_hosts_shield_section() -> str:
    hosts_path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"
    try:
        content = hosts_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    m = re.search(
        rf"{re.escape(HOSTS_MARKER_BEGIN)}(.*?){re.escape(HOSTS_MARKER_END)}",
        content,
        flags=re.DOTALL,
    )
    return m.group(1) if m else ""


def is_hosts_shield_active() -> bool:
    return bool(_read_hosts_shield_section())


def are_all_shielded_hosts_blocked() -> bool:
    section = _read_hosts_shield_section().lower()
    if not section:
        return False
    return all(host in section for host in SHIELDED_HOSTS)


def derive_package_sid(package_family_name: str) -> str:
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long

    advapi32.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.LPWSTR),
    ]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL

    advapi32.FreeSid.argtypes = [ctypes.c_void_p]
    advapi32.FreeSid.restype = ctypes.c_void_p

    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    psid = ctypes.c_void_p()
    hr = userenv.DeriveAppContainerSidFromAppContainerName(package_family_name, ctypes.byref(psid))
    if hr != 0 or not psid.value:
        raise RuntimeError(f"DeriveAppContainerSid failed: 0x{hr & 0xFFFFFFFF:08X}")

    str_ptr = wintypes.LPWSTR()
    try:
        ok = advapi32.ConvertSidToStringSidW(psid, ctypes.byref(str_ptr))
        if not ok or not str_ptr.value:
            raise RuntimeError("ConvertSidToStringSidW failed")
        return str(str_ptr.value)
    finally:
        if str_ptr.value:
            kernel32.LocalFree(str_ptr)
        advapi32.FreeSid(psid)


def find_claude_install_exe() -> str:
    cmd = (
        "$p = Get-AppxPackage -Name '*Claude*' | Select-Object -First 1; "
        "if ($p) { Join-Path $p.InstallLocation 'app\\claude.exe' }"
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        exe = res.stdout.strip()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return ""


def get_killswitch_status(package_family_name: str) -> FirewallStatus:
    try:
        sid = derive_package_sid(package_family_name)
        sid_err = ""
    except Exception as exc:
        sid = ""
        sid_err = str(exc)

    exe = find_claude_install_exe()
    code_bins = find_claude_code_binaries()
    hosts_on = is_hosts_shield_active()
    hosts_outdated = hosts_on and not are_all_shielded_hosts_blocked()
    cmd = (
        f"$r = Get-NetFirewallRule -DisplayName '{RULE_PREFIX}*' -ErrorAction SilentlyContinue | "
        "Where-Object { $_.Enabled -eq 'True' }; "
        f"$ex = $r | Where-Object {{ $_.DisplayName -eq '{RULE_PREFIX}Exe_IPv4' }} | Select-Object -First 1; "
        "$ep = if ($ex) { ($ex | Get-NetFirewallApplicationFilter).Program } else { '' }; "
        f"$cr = $r | Where-Object {{ $_.DisplayName -like '{RULE_PREFIX}Code_*_IPv4' }}; "
        "$cp = @($cr | ForEach-Object { ($_ | Get-NetFirewallApplicationFilter).Program }) -join ';'; "
        "\"$(($r | Measure-Object).Count)|$ep|$cp\""
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        raw_out = res.stdout.strip()
        parts = raw_out.split("|", 2)
        count = int((parts[0] if len(parts) > 0 else "0") or "0")
        rule_exe = (parts[1] if len(parts) > 1 else "").strip()
        code_raw = (parts[2] if len(parts) > 2 else "").strip()
        code_programs = [p.strip() for p in code_raw.split(";") if p.strip()]
        stale_exe = bool(exe and (not rule_exe or not paths_match(rule_exe, exe)))
        stale_code = bool(
            code_bins
            and any(not any(paths_match(rp, cb) for rp in code_programs) for cb in code_bins)
        )
        return FirewallStatus(
            enabled=count >= 2,
            rule_count=count,
            hosts_shield=hosts_on,
            package_sid=sid,
            claude_exe=exe,
            stale_exe_rule=stale_exe if count >= 2 else False,
            stale_code_rule=stale_code if count >= 2 else False,
            hosts_outdated=hosts_outdated,
            error=sid_err,
        )
    except Exception as exc:
        return FirewallStatus(
            enabled=False,
            rule_count=0,
            hosts_shield=hosts_on,
            package_sid=sid,
            claude_exe=exe,
            hosts_outdated=hosts_outdated,
            error=str(exc),
        )


def run_elevated_powershell(body_lines: list[str]) -> tuple[bool, str]:
    """Run PowerShell statements elevated via UAC and capture exact error message on failure."""
    class SHELLEXECUTEINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
            ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD),
            ("hIconOrMonitor", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    SEE_MASK_NOCLOSEPROCESS = 0x00000040
    SW_HIDE = 0
    WAIT_INFINITE = 0xFFFFFFFF

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    err_file = tempfile.NamedTemporaryFile("w", suffix=".err.txt", delete=False, encoding="utf-8")
    err_path = err_file.name
    err_file.close()
    err_escaped = err_path.replace("'", "''")

    wrapped = [
        "$ErrorActionPreference = 'Stop'",
        "try {",
        *[f"  {ln}" for ln in body_lines],
        "} catch {",
        f"  [System.IO.File]::WriteAllText('{err_escaped}', $_.Exception.Message, [System.Text.UTF8Encoding]::new($false))",
        "  exit 1",
        "}",
    ]

    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8-sig") as tf:
        tf.write("\n".join(wrapped) + "\n")
        ps1_path = tf.name

    try:
        sei = SHELLEXECUTEINFO()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFO)
        sei.fMask = SEE_MASK_NOCLOSEPROCESS
        sei.lpVerb = "runas"
        sei.lpFile = "powershell.exe"
        sei.lpParameters = f'-NoProfile -ExecutionPolicy Bypass -File "{ps1_path}"'
        sei.nShow = SW_HIDE

        if not shell32.ShellExecuteExW(ctypes.byref(sei)):
            err = ctypes.get_last_error()
            if err == 1223:
                return False, "Запрос прав администратора (UAC) отменён."
            return False, f"Ошибка UAC: {err}"

        if sei.hProcess:
            kernel32.WaitForSingleObject(sei.hProcess, WAIT_INFINITE)
            exit_code = wintypes.DWORD()
            kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(exit_code))
            kernel32.CloseHandle(sei.hProcess)
            if exit_code.value != 0:
                detail = ""
                try:
                    detail = Path(err_path).read_text(encoding="utf-8", errors="replace").strip()
                except OSError:
                    pass
                return False, detail or f"Код ошибки {exit_code.value}"
        return True, "OK"
    finally:
        for p in (ps1_path, err_path):
            try:
                os.remove(p)
            except OSError:
                pass


def _ps_hosts_remove_snippet() -> list[str]:
    return [
        "$hostsPath = Join-Path $env:SystemRoot 'System32\\drivers\\etc\\hosts'",
        "if (Test-Path $hostsPath) {",
        "  $raw = [System.IO.File]::ReadAllText($hostsPath)",
        f"  $pattern = '(?s)\\r?\\n?{HOSTS_MARKER_BEGIN}.*?{HOSTS_MARKER_END}\\r?\\n?'",
        "  $clean = [System.Text.RegularExpressions.Regex]::Replace($raw, $pattern, \"`r`n\").TrimEnd()",
        "  [System.IO.File]::WriteAllText($hostsPath, $clean + \"`r`n\", [System.Text.UTF8Encoding]::new($false))",
        "}",
    ]


def _ps_hosts_add_snippet() -> list[str]:
    v4_entries = "`r`n".join(f"0.0.0.0 {host}" for host in SHIELDED_HOSTS)
    v6_entries = "`r`n".join(f":: {host}" for host in SHIELDED_HOSTS)
    block = f"`r`n{HOSTS_MARKER_BEGIN}`r`n{v4_entries}`r`n{v6_entries}`r`n{HOSTS_MARKER_END}`r`n"
    return [
        *_ps_hosts_remove_snippet(),
        f"[System.IO.File]::AppendAllText($hostsPath, \"{block}\", [System.Text.UTF8Encoding]::new($false))",
        "Clear-DnsClientCache -ErrorAction SilentlyContinue",
    ]


def build_killswitch_ps_lines(package_family_name: str) -> list[str]:
    """Build PowerShell statements that apply Firewall rules (Package + Exe + CoworkSvc) and hosts shield."""
    sid = derive_package_sid(package_family_name)
    return [
        f"Get-NetFirewallRule -DisplayName '{RULE_PREFIX}*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule",
        (
            f"New-NetFirewallRule -DisplayName '{RULE_PREFIX}Pkg_IPv4' -Group '{RULE_GROUP}' "
            f"-Direction Outbound -Action Block -Profile Any -Package '{sid}' "
            f"-RemoteAddress @({NON_LOOPBACK_IPV4}) | Out-Null"
        ),
        (
            f"New-NetFirewallRule -DisplayName '{RULE_PREFIX}Pkg_IPv6' -Group '{RULE_GROUP}' "
            f"-Direction Outbound -Action Block -Profile Any -Package '{sid}' "
            f"-RemoteAddress @({NON_LOOPBACK_IPV6}) | Out-Null"
        ),
        "$pkg = Get-AppxPackage -Name '*Claude*' | Select-Object -First 1",
        "if ($pkg) {",
        "  $claudeExe = Join-Path $pkg.InstallLocation 'app\\Claude.exe'",
        "  if (Test-Path $claudeExe) {",
        f"    New-NetFirewallRule -DisplayName '{RULE_PREFIX}Exe_IPv4' -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $claudeExe -RemoteAddress @({NON_LOOPBACK_IPV4}) | Out-Null",
        f"    New-NetFirewallRule -DisplayName '{RULE_PREFIX}Exe_IPv6' -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $claudeExe -RemoteAddress @({NON_LOOPBACK_IPV6}) | Out-Null",
        "  }",
        "  $resDir = Join-Path $pkg.InstallLocation 'app\\resources'",
        "  if (Test-Path $resDir) {",
        "    $svcIdx = 0",
        "    Get-ChildItem -Path $resDir -Filter '*.exe' -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {",
        "      $svcIdx++",
        f"      New-NetFirewallRule -DisplayName ('{RULE_PREFIX}Svc_' + $svcIdx + '_IPv4') -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $_.FullName -RemoteAddress @({NON_LOOPBACK_IPV4}) | Out-Null",
        f"      New-NetFirewallRule -DisplayName ('{RULE_PREFIX}Svc_' + $svcIdx + '_IPv6') -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $_.FullName -RemoteAddress @({NON_LOOPBACK_IPV6}) | Out-Null",
        "    }",
        "  }",
        "}",
        "$codeRoots = @(",
        "  (Join-Path $env:APPDATA 'Claude\\claude-code'),",
        "  (Join-Path $env:APPDATA 'Claude\\claude-code-vm'),",
        "  (Join-Path $env:LOCALAPPDATA 'Claude\\claude-code'),",
        "  (Join-Path $env:LOCALAPPDATA 'Claude-Data\\claude-code'),",
        "  (Join-Path $env:LOCALAPPDATA 'Claude-Data\\claude-code-vm'),",
        "  (Join-Path $env:LOCALAPPDATA 'Claude-3p\\claude-code'),",
        "  (Join-Path $env:LOCALAPPDATA 'Claude-3p\\claude-code-vm'),",
        "  (Join-Path $env:LOCALAPPDATA 'Packages\\Claude_pzs8sxrjxfjjc\\LocalCache\\Local\\Claude-Data\\claude-code'),",
        "  (Join-Path $env:LOCALAPPDATA 'Packages\\Claude_pzs8sxrjxfjjc\\LocalCache\\Roaming\\Claude\\claude-code'),",
        "  (Join-Path $env:LOCALAPPDATA 'AnthropicClaude'),",
        "  (Join-Path $env:USERPROFILE '.local\\bin'),",
        "  (Join-Path $env:USERPROFILE '.local\\share\\claude')",
        ")",
        "$seenCode = @{}",
        "$codeIdx = 0",
        "foreach ($cr in $codeRoots) {",
        "  if ($cr -and (Test-Path $cr)) {",
        "    Get-ChildItem -Path $cr -Filter 'claude.exe' -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {",
        "      $cp = $_.FullName",
        "      $ck = $cp.ToLowerInvariant()",
        "      if (-not $seenCode.ContainsKey($ck)) {",
        "        $seenCode[$ck] = $true",
        "        $codeIdx++",
        f"        New-NetFirewallRule -DisplayName ('{RULE_PREFIX}Code_' + $codeIdx + '_IPv4') -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $cp -RemoteAddress @({NON_LOOPBACK_IPV4}) | Out-Null",
        f"        New-NetFirewallRule -DisplayName ('{RULE_PREFIX}Code_' + $codeIdx + '_IPv6') -Group '{RULE_GROUP}' -Direction Outbound -Action Block -Profile Any -Program $cp -RemoteAddress @({NON_LOOPBACK_IPV6}) | Out-Null",
        "      }",
        "    }",
        "  }",
        "}",
        *_ps_hosts_add_snippet(),
    ]


def enable_killswitch(package_family_name: str) -> tuple[bool, str]:
    return run_elevated_powershell(build_killswitch_ps_lines(package_family_name))


def disable_killswitch() -> tuple[bool, str]:
    lines = [
        f"Get-NetFirewallRule -DisplayName '{RULE_PREFIX}*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule",
        *_ps_hosts_remove_snippet(),
        "Clear-DnsClientCache -ErrorAction SilentlyContinue",
    ]
    return run_elevated_powershell(lines)
