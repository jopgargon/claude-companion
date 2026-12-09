"""Clipboard OAuth URL watcher that redirects copied claude.ai auth links
straight into our isolated proxy browser."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import threading
import time
from typing import Callable, Optional

CF_UNICODETEXT = 13

AUTH_URL_PREFIXES = (
    "https://claude.ai/login",
    "https://claude.ai/oauth",
    "https://claude.ai/magic-link",
    "https://claude.ai/sso",
    "https://accounts.anthropic.com/",
)


def _read_clipboard_text() -> str:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL

    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr) or ""
        finally:
            kernel32.GlobalUnlock(handle)
    except Exception:
        return ""
    finally:
        user32.CloseClipboard()


def _get_clipboard_seq() -> int:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetClipboardSequenceNumber.argtypes = []
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    return int(user32.GetClipboardSequenceNumber())


class AuthLinkWatcher:
    """Monitors clipboard changes while active and opens Claude OAuth URLs in proxy browser."""

    def __init__(self, on_auth_url: Callable[[str], None]) -> None:
        self._on_auth_url = on_auth_url
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_seq: int = 0
        self._last_opened_url: str = ""

    def start(self) -> None:
        self.stop()
        self._stop = threading.Event()
        self._last_seq = _get_clipboard_seq()

        def _loop() -> None:
            while not self._stop.wait(0.75):
                seq = _get_clipboard_seq()
                if seq == self._last_seq:
                    continue
                self._last_seq = seq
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

        self._thread = threading.Thread(target=_loop, name="AuthClipboardWatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
