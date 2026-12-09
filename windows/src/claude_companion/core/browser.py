"""Isolated proxy-only Chromium browser launcher (Chrome / Edge) for Claude login & billing.

Uses a dedicated user-data-dir outside the user's primary browser profile and forces:
  - HTTP/HTTPS traffic exclusively through http://127.0.0.1:<local_port>
  - Remote DNS resolution via --host-resolver-rules (zero local DNS leaks)
  - WebRTC non-proxied UDP disabled (zero WebRTC real-IP leaks)
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

CLAUDE_BILLING_URL = "https://claude.ai/upgrade"


def get_browser_profile_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home())
    profile = Path(appdata) / "ClaudeProxyGuard" / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def find_chromium_browser() -> Optional[tuple[str, Path]]:
    """Find installed Google Chrome or Microsoft Edge on Windows."""
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")

    candidates: list[tuple[str, Path]] = [
        ("Google Chrome", Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ("Google Chrome", Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    if local:
        candidates.append(("Google Chrome", Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"))

    candidates.extend(
        [
            ("Microsoft Edge", Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            ("Microsoft Edge", Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
        ]
    )

    for name, path in candidates:
        if path.exists():
            return name, path
    return None


def launch_proxy_browser(local_port: int, url: str = CLAUDE_BILLING_URL) -> str:
    """Launch an isolated Chrome/Edge window strictly bound to http://127.0.0.1:<local_port>."""
    found = find_chromium_browser()
    if not found:
        raise FileNotFoundError("Не найден Google Chrome или Microsoft Edge.")

    browser_name, exe = found
    profile_dir = get_browser_profile_dir()
    proxy_url = f"http://127.0.0.1:{local_port}"

    args = [
        str(exe),
        f"--user-data-dir={profile_dir}",
        f"--proxy-server={proxy_url}",
        "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1100,780",
        url,
    ]

    env = os.environ.copy()
    env.pop("PYTHONHOME", None)

    subprocess.Popen(
        args,
        env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    return browser_name
