"""Isolated proxy-only Chromium browser launcher (Chrome / Brave / Edge / Arc) on macOS.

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

from .config import get_app_support_dir

CLAUDE_BILLING_URL = "https://claude.ai/upgrade"


def get_browser_profile_dir() -> Path:
    profile = get_app_support_dir() / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def find_chromium_browser() -> Optional[tuple[str, Path]]:
    """Find installed Google Chrome, Brave, Microsoft Edge, Chromium, or Arc on macOS."""
    roots = [Path("/Applications"), Path.home() / "Applications"]
    specs = [
        ("Google Chrome", "Google Chrome.app/Contents/MacOS/Google Chrome"),
        ("Brave Browser", "Brave Browser.app/Contents/MacOS/Brave Browser"),
        ("Microsoft Edge", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ("Chromium", "Chromium.app/Contents/MacOS/Chromium"),
        ("Vivaldi", "Vivaldi.app/Contents/MacOS/Vivaldi"),
        ("Arc", "Arc.app/Contents/MacOS/Arc"),
    ]
    for root in roots:
        for label, rel in specs:
            p = root / rel
            if p.exists():
                return label, p
    return None


def launch_proxy_browser(local_port: int, url: str = CLAUDE_BILLING_URL) -> str:
    """Launch an isolated Chromium browser window strictly bound to http://127.0.0.1:<local_port>."""
    found = find_chromium_browser()
    if not found:
        raise FileNotFoundError(
            "Для защищённого прокси-окна нужен браузер на базе Chromium (Google Chrome, Brave или Edge) в /Applications."
        )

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
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return browser_name
