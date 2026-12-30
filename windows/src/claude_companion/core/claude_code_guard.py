"""Discovery and path classification for Claude Code CLI binaries vs Claude Desktop."""

from __future__ import annotations

import os
from pathlib import Path


def find_claude_code_binaries() -> tuple[str, ...]:
    """Locate all installed Claude Code CLI binaries (claude.exe) in user profile dirs."""
    roots: list[Path] = []
    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")
    userprofile = os.environ.get("USERPROFILE", "")

    if appdata:
        roots.append(Path(appdata) / "Claude" / "claude-code")
        roots.append(Path(appdata) / "Claude" / "claude-code-vm")
    if localappdata:
        roots.append(Path(localappdata) / "Claude" / "claude-code")
        roots.append(Path(localappdata) / "Claude-Data" / "claude-code")
        roots.append(Path(localappdata) / "Claude-Data" / "claude-code-vm")
        roots.append(Path(localappdata) / "Claude-3p" / "claude-code")
        roots.append(Path(localappdata) / "Claude-3p" / "claude-code-vm")
        roots.append(Path(localappdata) / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Local" / "Claude-Data" / "claude-code")
        roots.append(Path(localappdata) / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude" / "claude-code")
        roots.append(Path(localappdata) / "AnthropicClaude")
    if userprofile:
        roots.append(Path(userprofile) / ".local" / "bin")
        roots.append(Path(userprofile) / ".local" / "share" / "claude")

    found: list[str] = []
    seen_lower: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        try:
            for item in root.rglob("claude.exe"):
                if item.is_file():
                    resolved = str(item)
                    low = resolved.lower()
                    if low not in seen_lower:
                        seen_lower.add(low)
                        found.append(resolved)
        except OSError:
            continue
    return tuple(found)


def is_claude_code_cli_path(exe_path: str, cmd_line: str = "") -> bool:
    """Return True if process belongs to Claude Code CLI rather than Electron Claude Desktop."""
    p_low = (exe_path or "").strip().lower().replace("/", "\\")
    c_low = (cmd_line or "").strip().lower().replace("/", "\\")
    markers = (
        "\\claude-code\\",
        "\\claude-code-vm\\",
        "\\.local\\bin\\claude.exe",
        "\\.local\\share\\claude\\",
        "\\anthropicclaude\\",
    )
    return any(m in p_low or m in c_low for m in markers)


def is_claude_desktop_process(exe_path: str, cmd_line: str = "") -> bool:
    """Return True if process is the MSIX Electron Claude Desktop app."""
    if is_claude_code_cli_path(exe_path, cmd_line):
        return False
    p_low = (exe_path or "").strip().lower().replace("/", "\\")
    c_low = (cmd_line or "").strip().lower().replace("/", "\\")
    if "\\windowsapps\\" in p_low or "claude-desktop.exe" in c_low or "\\windowsapps\\" in c_low:
        return True
    # Fallback when ExecutablePath is restricted by OS permissions on packaged process
    return not p_low and ("claude.exe" in c_low)
