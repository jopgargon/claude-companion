"""Safe profile & device-ID trace cleaner for Claude Desktop.

Wipes local Anthropic device identifiers (ant-did, ant-device-registry, ccd-ids),
cookies, caches, crash/sentry queues, MSIX LocalCache, and isolated proxy-browser
cookies while preserving claude_desktop_config.json (user's MCP servers).
"""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Callable, Optional

from .. import DEFAULT_PACKAGE_FAMILY
from .launcher import stop_running_claude

PRESERVED_FILES = {"claude_desktop_config.json"}


def _get_target_dirs(package_family_name: str = DEFAULT_PACKAGE_FAMILY) -> list[Path]:
    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))

    return [
        appdata / "Claude",
        local / "Claude" / "logs",
        local / "Claude-Data",
        local / "Claude-3p",
        local / "Packages" / package_family_name / "LocalCache",
        appdata / "ClaudeProxyGuard" / "browser-profile",
    ]


def has_existing_claude_traces(package_family_name: str = DEFAULT_PACKAGE_FAMILY) -> bool:
    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    claude_roaming = appdata / "Claude"
    if not claude_roaming.exists():
        return False
    for item in claude_roaming.iterdir():
        if item.name not in PRESERVED_FILES:
            return True
    return False


def purge_claude_traces(
    preserve_mcp: bool = True,
    package_family_name: str = DEFAULT_PACKAGE_FAMILY,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> int:
    """Stop Claude Desktop and wipe all local session/device-ID traces.

    Returns the number of top-level files/directories removed.
    """
    if on_progress:
        on_progress("Закрываю фоновые процессы Claude...", 20)
    stop_running_claude()
    time.sleep(0.45)

    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    claude_roaming = appdata / "Claude"
    mcp_backup: bytes | None = None
    mcp_file = claude_roaming / "claude_desktop_config.json"

    if preserve_mcp and mcp_file.exists():
        try:
            mcp_backup = mcp_file.read_bytes()
        except OSError:
            mcp_backup = None

    if on_progress:
        on_progress("Удаляю старый Device ID и куки сессий...", 55)
    time.sleep(0.5)

    removed = 0
    dirs = _get_target_dirs(package_family_name)
    for idx, directory in enumerate(dirs):
        if idx == 2 and on_progress:
            on_progress("Вычищаю логи и кэш телеметрии (MCP сохраняю)...", 85)
        if not directory.exists():
            continue
        for child in list(directory.iterdir()):
            if preserve_mcp and directory == claude_roaming and child.name in PRESERVED_FILES:
                continue
            try:
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass

    if mcp_backup is not None:
        try:
            claude_roaming.mkdir(parents=True, exist_ok=True)
            mcp_file.write_bytes(mcp_backup)
        except OSError:
            pass

    time.sleep(0.45)
    if on_progress:
        on_progress("Все старые следы вычищены!", 100)
    time.sleep(0.25)

    return removed
