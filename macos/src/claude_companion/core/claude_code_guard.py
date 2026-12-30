"""Discovery and path classification for Claude Code CLI vs Claude.app on macOS."""

from __future__ import annotations

from pathlib import Path


def find_claude_code_binaries() -> tuple[str, ...]:
    """Locate installed Claude Code CLI binaries on macOS."""
    home = Path.home()
    roots = [
        home / "Library" / "Application Support" / "Claude" / "claude-code",
        home / ".local" / "bin",
        home / ".claude" / "local",
    ]
    direct_files = [
        Path("/opt/homebrew/bin/claude"),
        Path("/usr/local/bin/claude"),
    ]

    found: list[str] = []
    seen: set[str] = set()

    for f in direct_files:
        if f.is_file():
            s = str(f)
            if s not in seen:
                seen.add(s)
                found.append(s)

    for root in roots:
        if not root.exists():
            continue
        try:
            for item in root.rglob("claude"):
                if item.is_file():
                    s = str(item)
                    if s not in seen:
                        seen.add(s)
                        found.append(s)
        except OSError:
            continue
    return tuple(found)


def is_claude_code_cli_path(exe_path: str, cmd_line: str = "") -> bool:
    """Return True if process belongs to Claude Code CLI rather than Electron Claude.app."""
    p_low = (exe_path or "").strip().lower()
    c_low = (cmd_line or "").strip().lower()
    if ".app/contents/macos/" in p_low or ".app/contents/frameworks/" in p_low:
        return False
    if ".app/contents/macos/" in c_low or ".app/contents/frameworks/" in c_low:
        return False
    markers = (
        "/claude-code/",
        "/claude-code-vm/",
        "/.local/bin/claude",
        "/.local/share/claude/",
        "/homebrew/bin/claude",
        "/usr/local/bin/claude",
        "/@anthropic-ai/claude-code",
    )
    if any(m in p_low or m in c_low for m in markers):
        return True
    base = Path(p_low).name if p_low else ""
    return base == "claude" and "claude.app" not in c_low


def is_claude_desktop_process(exe_path: str, cmd_line: str = "") -> bool:
    """Return True if process belongs to Electron Claude.app on macOS."""
    if is_claude_code_cli_path(exe_path, cmd_line):
        return False
    p_low = (exe_path or "").strip().lower()
    c_low = (cmd_line or "").strip().lower()
    return "claude.app/contents/" in p_low or "claude.app/contents/" in c_low
