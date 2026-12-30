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
WM_COMMAND = 0x0111
WM_NULL = 0x0000
WM_CONTEXTMENU = 0x007B
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_GRAYED = 0x00000001
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080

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
    """Draw the 16-Bit Pixel Clawd mascot on a crisp 24x24 integer pixel grid upscaled via NEAREST."""
    g = 24
    img = Image.new("RGBA", (g, g), (0, 0, 0, 0))

    def px(x: int, y: int, w: int, h: int, hex_col: str) -> None:
        hc = hex_col.lstrip("#")
        rgba = (int(hc[0:2], 16), int(hc[2:4], 16), int(hc[4:6], 16), 255)
        for py in range(max(0, y), min(g, y + h)):
            for px_x in range(max(0, x), min(g, x + w)):
                img.putpixel((px_x, py), rgba)

    is_awake = state in ("active", "cleaned_ready", "waking", "installing", "cleaning", "searching")
    is_warn = state in ("claude_closed", "ask_clean", "missing_claude")
    is_err = state == "need_proxy"

    c_out = "#140E0C"
    if is_awake or is_warn:
        c_main, c_hi, c_shine, c_shade = "#E07A58", "#F49E80", "#FFD2C2", "#BD593A"
    elif is_err:
        c_main, c_hi, c_shine, c_shade = "#C96749", "#DF8468", "#F2B39E", "#9C452B"
    else:
        c_main, c_hi, c_shine, c_shade = "#A85B41", "#C27358", "#D9957E", "#82402A"

    # Blocky Pixel Clawd silhouette filling the tray icon cleanly (bx=3..20, by=3..16)
    px(4, 2, 16, 15, c_out)
    px(3, 3, 18, 13, c_out)
    px(4, 3, 16, 13, c_main)
    px(5, 3, 14, 1, c_hi)
    px(4, 15, 16, 1, c_shade)
    # Glossy corner highlight
    px(15, 4, 3, 1, c_shine)
    px(17, 5, 2, 2, c_shine)

    # Stubby left & right arms
    px(0, 8, 3, 4, c_out)
    px(1, 9, 3, 2, c_main)
    px(21, 8, 3, 4, c_out)
    px(20, 9, 3, 2, c_main)

    # 4 Iconic Legs at bottom (y=16..22)
    for idx, lx in enumerate((4, 8, 13, 17)):
        px(lx, 16, 3, 6, c_out)
        px(lx + 1, 16, 1, 5, c_main if idx % 2 == 0 else c_shade)

    # Expressive 16-bit eyes
    if state == "active" or state == "cleaned_ready":
        px(7, 7, 2, 4, c_out)
        px(15, 7, 2, 4, c_out)
        px(10, 12, 4, 1, "#7D331D")
        # Blue headphones earcups
        px(2, 5, 2, 5, "#3B78CC")
        px(20, 5, 2, 5, "#3B78CC")
    elif is_err:
        # X X pixel eyes
        for ex in (6, 15):
            px(ex, 7, 1, 1, c_out)
            px(ex + 2, 7, 1, 1, c_out)
            px(ex + 1, 8, 1, 1, c_out)
            px(ex, 9, 1, 1, c_out)
            px(ex + 2, 9, 1, 1, c_out)
    elif is_warn:
        px(7, 8, 2, 3, c_out)
        px(15, 8, 2, 3, c_out)
        px(6, 6, 2, 1, c_out)
        px(16, 6, 2, 1, c_out)
    else:
        # Sleeping closed eyes
        px(6, 9, 4, 1, c_out)
        px(14, 9, 4, 1, c_out)

    # Bottom-right crisp pixel status LED badge
    if state == "active":
        px(16, 16, 8, 8, c_out)
        px(17, 17, 6, 6, "#72F5A5")
        px(18, 18, 2, 2, "#DDFCE8")
    elif is_warn:
        px(16, 16, 8, 8, c_out)
        px(17, 17, 6, 6, "#FFC14D")
    elif is_err:
        px(16, 16, 8, 8, c_out)
        px(17, 17, 6, 6, "#FF7A73")

    if has_update:
        px(16, 0, 8, 8, c_out)
        px(17, 1, 6, 6, "#63C7FF")

    return img.resize((256, 256), Image.Resampling.NEAREST)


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
        self._on_toggle = on_toggle
        self._state = "sleeping"
        self._status_line = "Claude спит"
        self._has_update = False
        self._update_label = ""
        self._hwnd: Optional[int] = None
        self._hicon_cache: dict[tuple[str, bool], int] = {}
        self._temp_icos: list[Path] = []
        self._popup = StyledTrayPopup(
            on_show=on_show,
            on_billing=on_billing,
            on_quit=on_quit,
            on_toggle=on_toggle,
        )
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

        def _show_native_fallback_menu(hwnd_owner, px: int, py: int) -> None:
            hmenu = user32.CreatePopupMenu()
            if not hmenu:
                return
            try:
                user32.AppendMenuW(hmenu, MF_STRING | MF_GRAYED, 0, self._status_line)
                user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                user32.AppendMenuW(hmenu, MF_STRING, 101, "Открыть Компаньона")
                if self._on_toggle is not None:
                    tgl_lbl = "Усыпить Claude и туннель" if self._state == "active" else "Запустить Claude"
                    user32.AppendMenuW(hmenu, MF_STRING, 102, tgl_lbl)
                user32.AppendMenuW(hmenu, MF_STRING, 103, "Аккаунт и подписка")
                user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                user32.AppendMenuW(hmenu, MF_STRING, 104, "Закрыть Компаньона (Выход)")

                user32.SetForegroundWindow(hwnd_owner)
                cmd_id = user32.TrackPopupMenu(
                    hmenu,
                    TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                    px,
                    py,
                    0,
                    hwnd_owner,
                    None,
                )
                user32.PostMessageW(hwnd_owner, WM_NULL, 0, 0)
                if cmd_id == 101:
                    threading.Thread(target=self._on_show, daemon=True).start()
                elif cmd_id == 102 and self._on_toggle is not None:
                    threading.Thread(target=self._on_toggle, daemon=True).start()
                elif cmd_id == 103:
                    threading.Thread(target=self._on_billing, daemon=True).start()
                elif cmd_id == 104:
                    threading.Thread(target=self._on_quit, daemon=True).start()
            finally:
                user32.DestroyMenu(hmenu)

        def _wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TRAYICON:
                ev = int(lparam) & 0xFFFF
                if ev in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    threading.Thread(target=self._on_show, daemon=True).start()
                    return 0
                if ev in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    pt = wintypes.POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    if self._popup.is_alive:
                        self._popup.popup_at(
                            pt.x,
                            pt.y,
                            self._state,
                            self._status_line,
                            has_update=self._has_update,
                            update_label=self._update_label,
                        )
                    else:
                        _show_native_fallback_menu(hwnd, int(pt.x), int(pt.y))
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
