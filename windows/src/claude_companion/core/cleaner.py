"""Two-mode trace & device-ID cleaner for Claude Desktop & Claude Code on Windows.

Modes:
  1. "soft" (Мягкая чистка хвостов — сохранить чаты, сессии и вход):
     - Deletes telemetry/crash queues (Sentry, Crashpad), old application logs
       (which may record previous IPs or offline errors), Chromium network/GPU/code
       caches, Service Worker cache, and Network Persistent State.
     - PRESERVES login cookies (no sign-out!), local Code & Cowork chat sessions/spaces,
       downloaded claude-code binaries (~150 MB), and claude_desktop_config.json (MCP).

  2. "full" (Полный сброс ID — для смены аккаунта / после бана):
     - Everything in "soft" PLUS wipes hardware/install fingerprints (ant-did,
       ant-device-registry, ccd-ids, config.json device keys, userID in ~/.claude.json),
       Chromium Cookies / Local Storage / Session Storage / IndexedDB, and the isolated
       proxy-browser profile so a new account looks like a brand-new PC.
     - STILL PRESERVES local Code/Cowork session transcripts, claude-code binaries,
       and claude_desktop_config.json (MCP).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Callable, Optional

from .. import DEFAULT_PACKAGE_FAMILY
from .diag_log import diag
from .launcher import stop_running_claude

# Always keep MCP config, downloaded Claude Code engine binaries, and local Code/Cowork chat history
ALWAYS_PRESERVED_NAMES = {
    "claude_desktop_config.json",
    "claude-code",
    "claude-code-vm",
    "claude-code-worktrees",
    "claude-code-sessions",
    "local-agent-mode-sessions",
    "cowork-sessions",
    "spaces",
    "projects",
    "conversations",
    "transcripts",
}

# Exact telemetry, crash-report, log, and network-cache targets removed in SOFT mode
SOFT_CACHE_AND_TELEMETRY_NAMES = {
    "sentry",
    "Crashpad",
    "Crashpad-log",
    "logs",
    "Cache",
    "Code Cache",
    "GPUCache",
    "DawnCache",
    "DawnWebGPUCache",
    "DawnGraphiteCache",
    "GrShaderCache",
    "ShaderCache",
    "blob_storage",
    "Service Worker",
    "VideoDecodeStats",
    "webrtc_event_logs",
    "Network Persistent State",
    "TransportSecurity",
    "Reporting and NEL",
    "Reporting and NEL-journal",
    "Trust Tokens",
    "Trust Tokens-journal",
    "DIPS",
    "DIPS-journal",
    "DIPS-wal",
    "SharedStorage",
    "SharedStorage-wal",
}

# Additional device-ID & auth/session targets removed ONLY in FULL (new-account) mode
FULL_IDENTITY_AND_AUTH_NAMES = {
    "ant-did",
    "ant-device-registry",
    "ccd-ids",
    "install-id",
    "machine-id",
    "device-id",
    "config.json",
    "Local State",
    "Preferences",
    "Cookies",
    "Cookies-journal",
    "Network",
    "Local Storage",
    "Session Storage",
    "IndexedDB",
    "WebStorage",
    "Shared Dictionary",
    "Storage",
    "Session",
    "Sessions",
    ".start-second-entry",
    ".start-under-way",
    "stealth-relaunch",
}


def _get_claude_profile_dirs(package_family_name: str = DEFAULT_PACKAGE_FAMILY) -> list[Path]:
    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))

    return [
        appdata / "Claude",
        local / "Claude-Data",
        local / "Claude-3p",
        local / "Packages" / package_family_name / "LocalCache" / "Roaming" / "Claude",
        local / "Packages" / package_family_name / "LocalCache" / "Local" / "Claude-Data",
        local / "Packages" / package_family_name / "LocalCache" / "Local" / "Claude-3p",
    ]


def _get_log_only_dirs(package_family_name: str = DEFAULT_PACKAGE_FAMILY) -> list[Path]:
    local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return [
        local / "Claude" / "logs",
        local / "Claude-Data" / "logs",
        local / "Claude-3p" / "logs",
        local / "Packages" / package_family_name / "LocalCache" / "Local" / "Claude" / "logs",
    ]


def has_existing_claude_traces(package_family_name: str = DEFAULT_PACKAGE_FAMILY) -> bool:
    for prof in _get_claude_profile_dirs(package_family_name):
        if not prof.exists():
            continue
        try:
            for item in prof.iterdir():
                if item.name not in ALWAYS_PRESERVED_NAMES:
                    return True
        except OSError:
            continue
    return False


def _remove_path(target: Path) -> bool:
    if not target.exists() and not target.is_symlink():
        return False
    try:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target, ignore_errors=True)
        else:
            target.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _scrub_cli_claude_json_userid() -> bool:
    """Remove telemetry userID/anonymousId from ~/.claude.json while keeping CLI projects & settings."""
    userprofile = Path(os.environ.get("USERPROFILE") or str(Path.home()))
    claude_json = userprofile / ".claude.json"
    if not claude_json.exists():
        return False
    try:
        raw = claude_json.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return False
        changed = False
        for key in ("userID", "anonymousId", "deviceId", "installId", "statsigStableId"):
            if key in data:
                data.pop(key, None)
                changed = True
        if changed:
            claude_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            return True
    except Exception:
        pass
    return False


def purge_claude_traces(
    mode: str = "soft",
    preserve_mcp: bool = True,
    package_family_name: str = DEFAULT_PACKAGE_FAMILY,
    on_progress: Optional[Callable[[str, int], None]] = None,
) -> int:
    """Stop Claude Desktop and clean traces according to mode ('soft' or 'full').

    - mode='soft': wipes telemetry/Sentry/Crashpad, logs, and network caches while
      keeping login session, chats, Code/Cowork sessions, claude-code engine, and MCP.
    - mode='full': also wipes ant-did/device IDs, cookies, storage, CLI userID, and
      proxy-browser cookies for safe login into a new account.
    """
    clean_mode = "full" if str(mode).strip().lower() == "full" else "soft"
    diag.info("CLEAN", f"Запуск очистки следов (режим={clean_mode}, preserve_mcp={preserve_mcp})")

    if on_progress:
        on_progress("Закрываю фоновые процессы Claude...", 18)
    stop_running_claude()
    time.sleep(0.45)

    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    profile_dirs = _get_claude_profile_dirs(package_family_name)

    # Backup claude_desktop_config.json across any profile dir where it exists
    mcp_backups: list[tuple[Path, bytes]] = []
    if preserve_mcp:
        for pdir in profile_dirs:
            mcp_file = pdir / "claude_desktop_config.json"
            if mcp_file.exists():
                try:
                    mcp_backups.append((mcp_file, mcp_file.read_bytes()))
                except OSError:
                    pass

    if on_progress:
        if clean_mode == "soft":
            on_progress("Убираю логи, очереди телеметрии и сетевой кэш (чаты и вход сохраняю)...", 52)
        else:
            on_progress("Сбрасываю Device ID, куки и телеметрию (чаты и MCP сохраняю)...", 52)
    time.sleep(0.4)

    removed = 0

    # 1. Clean dedicated log directories
    for ldir in _get_log_only_dirs(package_family_name):
        if not ldir.exists():
            continue
        try:
            for child in list(ldir.iterdir()):
                if _remove_path(child):
                    removed += 1
        except OSError:
            pass

    # 2. Clean inside each Claude Desktop profile root
    soft_low = {n.lower() for n in SOFT_CACHE_AND_TELEMETRY_NAMES}
    full_low = soft_low | {n.lower() for n in FULL_IDENTITY_AND_AUTH_NAMES}
    keep_low = {n.lower() for n in ALWAYS_PRESERVED_NAMES}

    for pdir in profile_dirs:
        if not pdir.exists():
            continue

        # In soft mode also clean Network sub-caches WITHOUT touching Network\Cookies!
        net_dir = pdir / "Network"
        if clean_mode == "soft" and net_dir.exists() and net_dir.is_dir():
            for net_item in (
                "Network Persistent State",
                "TransportSecurity",
                "Reporting and NEL",
                "Reporting and NEL-journal",
                "Trust Tokens",
                "Trust Tokens-journal",
            ):
                if _remove_path(net_dir / net_item):
                    removed += 1

        try:
            children = list(pdir.iterdir())
        except OSError:
            continue

        for child in children:
            cname_low = child.name.lower()
            if cname_low in keep_low:
                continue
            if not preserve_mcp and cname_low == "claude_desktop_config.json":
                if _remove_path(child):
                    removed += 1
                continue

            if clean_mode == "soft":
                if cname_low in soft_low or cname_low.endswith(".log") or cname_low.startswith(" sentry"):
                    if _remove_path(child):
                        removed += 1
            else:
                # Full identity reset: remove explicit identity/auth/cache targets
                if (
                    cname_low in full_low
                    or cname_low.startswith("ant-")
                    or cname_low.endswith(".log")
                    or cname_low.startswith("singleton")
                ):
                    if _remove_path(child):
                        removed += 1

    # 3. Full mode extras: wipe isolated proxy-browser cookies & scrub CLI userID in ~/.claude.json
    if clean_mode == "full":
        if on_progress:
            on_progress("Очищаю куки прокси-браузера и ID в конфиге CLI...", 84)
        browser_prof = appdata / "ClaudeProxyGuard" / "browser-profile"
        if browser_prof.exists():
            try:
                for child in list(browser_prof.iterdir()):
                    if _remove_path(child):
                        removed += 1
            except OSError:
                pass
        if _scrub_cli_claude_json_userid():
            removed += 1
    else:
        if on_progress:
            on_progress("Проверяю сохранность чатов, сессий Code и настроек MCP...", 86)

    # Restore MCP configs if any parent operation touched them
    for mcp_file, mcp_bytes in mcp_backups:
        try:
            if not mcp_file.exists():
                mcp_file.parent.mkdir(parents=True, exist_ok=True)
                mcp_file.write_bytes(mcp_bytes)
        except OSError:
            pass

    time.sleep(0.35)
    diag.ok("CLEAN", f"Очистка завершена (режим={clean_mode}, удалено объектов={removed})")
    if on_progress:
        if clean_mode == "soft":
            on_progress("Хвосты убраны! Чаты, сессии и вход сохранены.", 100)
        else:
            on_progress("Полный сброс ID выполнен! Готово для нового аккаунта.", 100)
    time.sleep(0.25)

    return removed
