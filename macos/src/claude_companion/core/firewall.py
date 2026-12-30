"""macOS Kill-Switch: /etc/hosts shield + kernel pf (pfctl) Anthropic CIDR block.

Blocks all direct non-proxied traffic to Anthropic domains and official Anthropic IP
blocks (160.79.104.0/23 and 2607:6bc0::/48) on physical interfaces while allowing
traffic sent through the local VLESS / HTTP / SOCKS5 tunnel on 127.0.0.1:<port>.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

HOSTS_PATH = Path("/etc/hosts")
PF_ANCHOR_FILE = Path("/etc/pf.anchors/com.claudecompanion")
PF_ANCHOR_NAME = "com.apple/claudecompanion"

HOSTS_MARKER_BEGIN = "# BEGIN ClaudeProxyGuard"
HOSTS_MARKER_END = "# END ClaudeProxyGuard"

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

# Official Anthropic direct ASN prefixes (AS399358) blocked on non-loopback interfaces
ANTHROPIC_CIDRS_V4 = ("160.79.104.0/23",)
ANTHROPIC_CIDRS_V6 = ("2607:6bc0::/48",)


@dataclass(frozen=True)
class FirewallStatus:
    enabled: bool
    rule_count: int
    hosts_shield: bool
    package_sid: str = "macOS-pf-hosts"
    claude_exe: str = ""
    stale_exe_rule: bool = False
    stale_code_rule: bool = False
    hosts_outdated: bool = False
    error: str = ""

    @property
    def rules_need_refresh(self) -> bool:
        return self.hosts_outdated or (self.hosts_shield and not PF_ANCHOR_FILE.exists())


def find_claude_install_exe() -> str:
    candidates = [
        Path("/Applications/Claude.app/Contents/MacOS/Claude"),
        Path.home() / "Applications" / "Claude.app" / "Contents" / "MacOS" / "Claude",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return ""


def _read_hosts_shield_section() -> str:
    try:
        content = HOSTS_PATH.read_text(encoding="utf-8", errors="ignore")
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


def get_killswitch_status(_package_family_name: str = "") -> FirewallStatus:
    exe = find_claude_install_exe()
    hosts_on = is_hosts_shield_active()
    pf_on = PF_ANCHOR_FILE.exists()
    hosts_outdated = hosts_on and not are_all_shielded_hosts_blocked()
    rule_count = (1 if hosts_on else 0) + (1 if pf_on else 0)
    return FirewallStatus(
        enabled=hosts_on and pf_on,
        rule_count=rule_count,
        hosts_shield=hosts_on,
        claude_exe=exe,
        hosts_outdated=hosts_outdated,
    )


def run_elevated_shell(script_body: str) -> tuple[bool, str]:
    """Execute a bash script with macOS administrator privileges (Touch ID / Password prompt)."""
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as tf:
        tf.write("#!/bin/bash\nset -euo pipefail\n" + script_body + "\n")
        script_path = tf.name

    os.chmod(script_path, 0o700)
    try:
        apple_cmd = f'do shell script "/bin/bash \'{script_path}\'" with administrator privileges'
        res = subprocess.run(
            ["/usr/bin/osascript", "-e", apple_cmd],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip()
            if "-128" in err or "User canceled" in err or "отмен" in err.lower():
                return False, "Запрос прав администратора macOS отменён."
            return False, err or f"Код ошибки {res.returncode}"
        return True, "OK"
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            os.remove(script_path)
        except OSError:
            pass


def build_killswitch_shell_script() -> str:
    """Build bash script updating /etc/hosts, flushing mDNSResponder, and loading pf anchor."""
    v4_lines = "\n".join(f"0.0.0.0 {h}" for h in SHIELDED_HOSTS)
    v6_lines = "\n".join(f":: {h}" for h in SHIELDED_HOSTS)
    pf_rules: list[str] = ["# Claude Companion outbound direct-leak guard"]
    for cidr in ANTHROPIC_CIDRS_V4:
        pf_rules.append(f"block drop out quick inet from any to {cidr}")
    for cidr in ANTHROPIC_CIDRS_V6:
        pf_rules.append(f"block drop out quick inet6 from any to {cidr}")
    pf_text = "\n".join(pf_rules) + "\n"

    return f"""
python3 - <<'PYEOF'
import pathlib, re

hosts_path = pathlib.Path("/etc/hosts")
raw = hosts_path.read_text(encoding="utf-8", errors="ignore") if hosts_path.exists() else ""
pattern = r"(?s)\\n?{re.escape(HOSTS_MARKER_BEGIN)}.*?{re.escape(HOSTS_MARKER_END)}\\n?"
clean = re.sub(pattern, "\\n", raw).rstrip()
block = (
    "\\n\\n{HOSTS_MARKER_BEGIN}\\n"
    + {v4_lines!r}
    + "\\n"
    + {v6_lines!r}
    + "\\n{HOSTS_MARKER_END}\\n"
)
hosts_path.write_text(clean + block, encoding="utf-8")

anchor_path = pathlib.Path("{PF_ANCHOR_FILE}")
anchor_path.parent.mkdir(parents=True, exist_ok=True)
anchor_path.write_text({pf_text!r}, encoding="utf-8")
PYEOF

/sbin/pfctl -a "{PF_ANCHOR_NAME}" -f "{PF_ANCHOR_FILE}" >/dev/null 2>&1 || true
/sbin/pfctl -E >/dev/null 2>&1 || true
/usr/bin/dscacheutil -flushcache >/dev/null 2>&1 || true
/usr/bin/killall -HUP mDNSResponder >/dev/null 2>&1 || true
"""


def enable_killswitch(_package_family_name: str = "") -> tuple[bool, str]:
    return run_elevated_shell(build_killswitch_shell_script())


def disable_killswitch() -> tuple[bool, str]:
    script = f"""
python3 - <<'PYEOF'
import pathlib, re

hosts_path = pathlib.Path("/etc/hosts")
if hosts_path.exists():
    raw = hosts_path.read_text(encoding="utf-8", errors="ignore")
    pattern = r"(?s)\\n?{re.escape(HOSTS_MARKER_BEGIN)}.*?{re.escape(HOSTS_MARKER_END)}\\n?"
    clean = re.sub(pattern, "\\n", raw).rstrip() + "\\n"
    hosts_path.write_text(clean, encoding="utf-8")

anchor_path = pathlib.Path("{PF_ANCHOR_FILE}")
if anchor_path.exists():
    anchor_path.unlink()
PYEOF

/sbin/pfctl -a "{PF_ANCHOR_NAME}" -F all >/dev/null 2>&1 || true
/usr/bin/dscacheutil -flushcache >/dev/null 2>&1 || true
/usr/bin/killall -HUP mDNSResponder >/dev/null 2>&1 || true
"""
    return run_elevated_shell(script)
