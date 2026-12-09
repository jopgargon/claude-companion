"""Safe profile & device-ID trace cleaner for Claude.app on macOS.

Wipes local Anthropic device identifiers, cookies, caches, ShipIt logs, HTTPStorages,
and isolated proxy-browser cookies under ~/Library while preserving
claude_desktop_config.json (user's MCP servers).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Callable, Optional

from .. import DEFAULT_BUNDLE_ID
from .config import get_app_support_dir
from .launcher import stop_running_claude

PRESERVED_FILES = {"claude_desktop_config.json", "claude-code"}


def _get_claude_support_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "Claude"


def _get_target_paths(bundle_id: str = DEFAULT_BUNDLE_ID) -> list[Path]:
    lib = Path.home() / "Library"
    return [
        _get_claude_support_dir(),
        lib / "Logs" / "Claude",
        lib / "Caches" / bundle_id,
        lib / "Caches" / f"{bundle_id}.ShipIt",
        lib / "HTTPStorages" / bundle_id,
        lib / "Saved Application State" / f"{bundle_id}.savedState",
        lib / "Preferences" / f"{bundle_id}.plist",
        get_app_support_dir() / "browser-profile",
    ]


def has_existing_claude_traces(_package_family_name: str = DEFAULT_BUNDLE_ID) -> bool:
    support = _get_claude_support_dir()
    if not support.exists():
        return False
    for item in support.iterdir():
        if item.name not in PRESERVED_FILES:
            return True
    return False


def purge_claude_traces(
    preserve_mcp: bool = True,
    package_family_name: str = DEFAULT_BUNDLE_ID,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> int:
    """Stop Claude.app and wipe all local session/device-ID traces while preserving MCP config."""
    if on_progress:
        on_progress("Закрываю фоновые процессы Claude...", 20)
    stop_running_claude()
    time.sleep(0.45)

    claude_support = _get_claude_support_dir()
    mcp_backup: bytes | None = None
    mcp_file = claude_support / "claude_desktop_config.json"

    if preserve_mcp and mcp_file.exists():
        try:
            mcp_backup = mcp_file.read_bytes()
        except OSError:
            mcp_backup = None

    if on_progress:
        on_progress("Удаляю старый Device ID и куки сессий...", 55)
    time.sleep(0.45)

    removed = 0
    targets = _get_target_paths(package_family_name or DEFAULT_BUNDLE_ID)
    for idx, target in enumerate(targets):
        if idx == 2 and on_progress:
            on_progress("Вычищаю логи и кэши ~/Library (MCP сохраняю)...", 85)
        if not target.exists():
            continue

        if target.is_file():
            try:
                target.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
            continue

        for child in list(target.iterdir()):
            if preserve_mcp and target == claude_support and child.name in PRESERVED_FILES:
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
            claude_support.mkdir(parents=True, exist_ok=True)
            mcp_file.write_bytes(mcp_backup)
        except OSError:
            pass

    time.sleep(0.35)
    if on_progress:
        on_progress("Все старые следы вычищены!", 100)
    time.sleep(0.2)
    return removed
