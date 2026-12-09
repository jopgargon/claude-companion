"""macOS Clipboard OAuth URL watcher redirecting copied claude.ai auth links
into the isolated proxy browser."""

from __future__ import annotations

import subprocess
import threading
from typing import Callable, Optional

AUTH_URL_PREFIXES = (
    "https://claude.ai/login",
    "https://claude.ai/oauth",
    "https://claude.ai/magic-link",
    "https://claude.ai/sso",
    "https://accounts.anthropic.com/",
    "https://portal.anthropic.com/",
)


def _get_pasteboard_change_count() -> Optional[int]:
    try:
        from AppKit import NSPasteboard  # type: ignore[import-not-found]

        return int(NSPasteboard.generalPasteboard().changeCount())
    except Exception:
        return None


def _read_clipboard_text() -> str:
    try:
        from AppKit import NSPasteboard, NSPasteboardTypeString  # type: ignore[import-not-found]

        val = NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)
        return str(val) if val else ""
    except Exception:
        pass

    try:
        res = subprocess.run(
            ["/usr/bin/pbpaste"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        return res.stdout or ""
    except Exception:
        return ""


class AuthLinkWatcher:
    """Monitors macOS pasteboard changes while active and opens Claude OAuth URLs in proxy browser."""

    def __init__(self, on_auth_url: Callable[[str], None]) -> None:
        self._on_auth_url = on_auth_url
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_count: Optional[int] = None
        self._last_opened_url: str = ""

    def start(self) -> None:
        self.stop()
        self._stop = threading.Event()
        self._last_count = _get_pasteboard_change_count()

        def _loop() -> None:
            while not self._stop.wait(0.85):
                cur_count = _get_pasteboard_change_count()
                if cur_count is not None:
                    if cur_count == self._last_count:
                        continue
                    self._last_count = cur_count

                text = _read_clipboard_text().strip()
                if not text or len(text) > 2048 or " " in text:
                    continue
                low = text.lower()
                if any(low.startswith(prefix) for prefix in AUTH_URL_PREFIXES):
                    if text != self._last_opened_url:
                        self._last_opened_url = text
                        try:
                            self._on_auth_url(text)
                        except Exception:
                            pass

        self._thread = threading.Thread(target=_loop, name="MacAuthClipboardWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
