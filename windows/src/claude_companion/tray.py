"""Native Win32 System Tray controller with Anthropic mascot head icon
and custom dark popup menu (zero system white menus)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw

from . import APP_NAME
from .tray_popup import StyledTrayPopup

WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_DESTROY = 0x0002
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002

NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_NONE = 0x00000000

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010


def _draw_mascot_head_tray_image(state: str, has_update: bool = False) -> Image.Image:
    """Draw the Anthropic mascot head with top tuft, status dot & optional update badge (256x256 supersampled)."""
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    body_fill = "#D97757" if state in ("active", "claude_closed") else "#9E563E"

    # Cute top tuft
    d.ellipse((s * 0.41, s * 0.04, s * 0.59, s * 0.22), fill=body_fill)

    # Rounded square head (occupies full tray canvas cleanly so it's super legible at 16-24px!)
    d.rounded_rectangle(
        (int(s * 0.08), int(s * 0.14), int(s * 0.92), int(s * 0.92)),
        radius=int(s * 0.24),
        fill=body_fill,
        outline="#1A1916",
        width=6,
    )

    if state == "active":
        # Bright awake eyes + white highlights + smile
        d.ellipse((s * 0.25, s * 0.38, s * 0.41, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.31, s * 0.41, s * 0.38, s * 0.48), fill="#F3EFE6")

        d.ellipse((s * 0.59, s * 0.38, s * 0.75, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.65, s * 0.41, s * 0.72, s * 0.48), fill="#F3EFE6")

        d.arc((s * 0.35, s * 0.52, s * 0.65, s * 0.76), start=18, end=162, fill="#1A1916", width=11)
        # Green active corner dot
        d.ellipse((s * 0.68, s * 0.68, s * 0.98, s * 0.98), fill="#65B883", outline="#1A1916", width=8)
    elif state == "claude_closed":
        # Alert eyes + amber warning badge
        d.ellipse((s * 0.25, s * 0.40, s * 0.40, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.60, s * 0.40, s * 0.75, s * 0.56), fill="#1A1916")
        d.line((s * 0.38, s * 0.70, s * 0.62, s * 0.70), fill="#1A1916", width=11)
        d.ellipse((s * 0.66, s * 0.66, s * 0.98, s * 0.98), fill="#E5A93C", outline="#1A1916", width=8)
    else:
        # Sleeping curved eyes
        d.arc((s * 0.23, s * 0.42, s * 0.43, s * 0.58), start=15, end=165, fill="#1A1916", width=12)
        d.arc((s * 0.57, s * 0.42, s * 0.77, s * 0.58), start=15, end=165, fill="#1A1916", width=12)
        d.ellipse((s * 0.46, s * 0.67, s * 0.54, s * 0.75), fill="#1A1916")

    if has_update:
        # Distinct sky-blue update badge on top-right corner so updates are immediately visible in tray
        d.ellipse((s * 0.66, s * 0.02, s * 0.98, s * 0.34), fill="#55B8FF", outline="#1A1916", width=8)

    return img


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


class TrayController:
    """Pure Win32 Shell_NotifyIcon controller paired with StyledTrayPopup."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_billing: Callable[[], None],
        on_quit: Callable[[], None],
        on_toggle: Optional[Callable[[], None]] = None,  # kept optional for compatibility
    ) -> None:
        self._on_show = on_show
        self._on_billing = on_billing
        self._on_quit = on_quit
        self._state = "sleeping"
        self._status_line = "Claude спит"
        self._has_update = False
        self._update_label = ""
        self._hwnd: Optional[int] = None
        self._hicon_cache: dict[tuple[str, bool], int] = {}
        self._temp_icos: list[Path] = []
        self._popup = StyledTrayPopup(on_show=on_show, on_billing=on_billing, on_quit=on_quit)
        self._thread: Optional[threading.Thread] = None
        self._wndproc_ref: Optional[WNDPROC] = None

    def _get_hicon(self, state: str, has_update: bool = False) -> int:
        key = (state, has_update)
        if key in self._hicon_cache:
            return self._hicon_cache[key]
        img = _draw_mascot_head_tray_image(state, has_update=has_update)
        with tempfile.NamedTemporaryFile(suffix=".ico", delete=False) as tf:
            ico_path = Path(tf.name)
        img.save(ico_path, format="ICO", sizes=[(64, 64), (32, 32), (24, 24), (16, 16)])
        self._temp_icos.append(ico_path)
        hicon = ctypes.windll.user32.LoadImageW(0, str(ico_path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
        self._hicon_cache[key] = int(hicon)
        return int(hicon)

    def start(self) -> None:
        self._popup.start()
        self._thread = threading.Thread(target=self._win32_loop, name="Win32TrayThread", daemon=True)
        self._thread.start()

    def _win32_loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        shell32 = ctypes.windll.shell32

        try:
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t

        def _wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAYICON:
                if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    threading.Thread(target=self._on_show, daemon=True).start()
                    return 0
                if lparam == WM_RBUTTONUP:
                    pt = wintypes.POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    self._popup.popup_at(
                        pt.x,
                        pt.y,
                        self._state,
                        self._status_line,
                        has_update=self._has_update,
                        update_label=self._update_label,
                    )
                    return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(_wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "ClaudeCompanionTrayWndClass"

        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        user32.RegisterClassW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(0, cls_name, cls_name, 0, 0, 0, 0, 0, 0, 0, hinst, None)
        self._hwnd = hwnd

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._get_hicon(self._state, self._has_update)
        nid.szTip = f"{APP_NAME} — {self._status_line}"[:127]
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def update(
        self,
        state: str,
        status_line: str,
        has_update: bool = False,
        update_label: str = "",
    ) -> None:
        self._state = state
        self._status_line = status_line
        self._has_update = has_update
        self._update_label = update_label
        if not self._hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_ICON | NIF_TIP
        nid.hIcon = self._get_hicon(state, has_update=has_update)
        tip_suffix = f" [Обновление {update_label}]" if has_update and update_label else ""
        nid.szTip = f"{APP_NAME} — {status_line}{tip_suffix}"[:127]
        ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def notify(self, title: str, message: str) -> None:
        if not self._hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_INFO
        nid.szInfoTitle = title[:63]
        nid.szInfo = message[:255]
        nid.dwInfoFlags = NIIF_NONE
        ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def stop(self) -> None:
        self._popup.stop()
        if self._hwnd:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            ctypes.windll.user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)
            self._hwnd = None
        for p in self._temp_icos:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
