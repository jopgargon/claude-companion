"""Custom borderless dark popup menu for the Windows System Tray.

Uses pure Win32 physical coordinates (GetCursorPos + MonitorFromPoint rcWork +
SetWindowPos) so popup placement is pixel-accurate right above the tray icon
regardless of Windows HiDPI scaling (100%, 125%, 150%, 200%) or multi-monitor setups.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import queue
import threading
import tkinter as tk
from typing import Callable, Optional
from PIL import Image, ImageDraw, ImageTk

from .core.diag_log import diag

BG_OUTER = "#010203"
CARD_BG = "#1E1C18"
CARD_HOVER = "#2B2822"
BORDER = "#3A362F"
TEXT_MAIN = "#F3EFE6"
TEXT_MUTED = "#9B9589"
ACCENT = "#D97757"
GREEN = "#65B883"
AMBER = "#E5A93C"
DANGER = "#E06C65"

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
MONITOR_DEFAULTTONEAREST = 2


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class POINT_STRUCT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _enable_per_monitor_dpi_v2() -> int:
    user32 = ctypes.windll.user32
    try:
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        return int(user32.GetDpiForSystem())
    except Exception:
        return 96


def _position_popup_near_tray(hwnd: int, cursor_x: int, cursor_y: int) -> None:
    """Place the popup window right above the taskbar at (cursor_x, cursor_y) in physical pixels."""
    user32 = ctypes.windll.user32

    win_rect = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(win_rect))
    win_w = max(220, win_rect.right - win_rect.left)
    win_h = max(120, win_rect.bottom - win_rect.top)

    pt = POINT_STRUCT(cursor_x, cursor_y)
    user32.MonitorFromPoint.argtypes = [POINT_STRUCT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)

    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        work = mi.rcWork
    else:
        work = wintypes.RECT(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1) - 48)

    # Align horizontally near cursor, clamped inside monitor work area with 8px margin
    px = min(max(work.left + 8, cursor_x - win_w + 20), work.right - win_w - 8)
    # Place right above the cursor / taskbar top edge (work.bottom is right above taskbar!)
    py = min(max(work.top + 8, cursor_y - win_h - 10), work.bottom - win_h - 8)

    user32.SetWindowPos(
        wintypes.HWND(hwnd),
        wintypes.HWND(HWND_TOPMOST),
        int(px),
        int(py),
        0,
        0,
        SWP_NOSIZE | SWP_SHOWWINDOW,
    )
    user32.SetForegroundWindow(wintypes.HWND(hwnd))


def _make_item_icon(kind: str, color: str, out_px: int = 16) -> Image.Image:
    """Render crisp supersampled vector-style icons via Pillow."""
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if kind == "open":
        d.rounded_rectangle((8, 10, 56, 54), radius=10, outline=color, width=5)
        d.line((8, 22, 56, 22), fill=color, width=5)
    elif kind == "billing":
        d.rounded_rectangle((6, 14, 58, 50), radius=9, outline=color, width=5)
        d.line((8, 26, 56, 26), fill=color, width=5)
        d.line((16, 38, 30, 38), fill=color, width=5)
    elif kind == "toggle":
        d.ellipse((10, 10, 54, 54), outline=color, width=5)
        d.polygon([(26, 20), (26, 44), (45, 32)], fill=color)
    elif kind == "quit":
        d.arc((12, 14, 52, 54), start=300, end=240, fill=color, width=5)
        d.line((32, 8, 32, 30), fill=color, width=5)

    return img.resize((out_px, out_px), Image.Resampling.LANCZOS)


class StyledTrayPopup:
    """Dedicated hidden Tk loop that displays a custom dark tray menu on demand."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_billing: Callable[[], None],
        on_quit: Callable[[], None],
        on_toggle: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_show = on_show
        self._on_billing = on_billing
        self._on_quit = on_quit
        self._on_toggle = on_toggle
        self._cmd_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._thread = threading.Thread(target=self._run_tk_safe, name="TrayPopupThread", daemon=True)
        self._started = False

    @property
    def is_alive(self) -> bool:
        return self._started and self._thread.is_alive()

    def start(self) -> None:
        if not self._started:
            self._started = True
            self._thread.start()

    def popup_at(
        self,
        x: int,
        y: int,
        state: str,
        status_line: str,
        has_update: bool = False,
        update_label: str = "",
    ) -> None:
        self._cmd_queue.put(("popup", (x, y, state, status_line, has_update, update_label)))

    def stop(self) -> None:
        self._cmd_queue.put(("stop", None))

    def _run_tk_safe(self) -> None:
        try:
            self._run_tk()
        except Exception as exc:
            diag.exception("TRAY", "Сбой кастомного Tk-меню трея (включён резервный Win32-попап)", exc)

    def _run_tk(self) -> None:
        dpi = _enable_per_monitor_dpi_v2()
        scale = max(1.0, dpi / 96.0)

        root = tk.Tk()
        root.withdraw()
        try:
            root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=BG_OUTER)
        try:
            root.wm_attributes("-transparentcolor", BG_OUTER)
        except Exception:
            pass

        ic_px = max(16, int(round(16 * scale)))
        icons = {
            "open": ImageTk.PhotoImage(_make_item_icon("open", TEXT_MAIN, ic_px)),
            "toggle": ImageTk.PhotoImage(_make_item_icon("toggle", GREEN, ic_px)),
            "billing": ImageTk.PhotoImage(_make_item_icon("billing", ACCENT, ic_px)),
            "quit": ImageTk.PhotoImage(_make_item_icon("quit", DANGER, ic_px)),
        }

        outer = tk.Frame(
            root,
            bg=CARD_BG,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=8,
            pady=8,
        )
        outer.pack(fill=tk.BOTH, expand=True)

        hdr = tk.Frame(outer, bg=CARD_BG, padx=8, pady=5)
        hdr.pack(fill=tk.X)
        dot_canvas = tk.Canvas(hdr, width=9, height=9, bg=CARD_BG, highlightthickness=0)
        dot_canvas.pack(side=tk.LEFT, padx=(0, 7))
        dot_id = dot_canvas.create_oval(1, 1, 8, 8, fill=TEXT_MUTED, outline="")

        lbl_status = tk.Label(
            hdr,
            text="Claude спит",
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        lbl_status.pack(side=tk.LEFT, fill=tk.X, expand=True)

        update_banner = tk.Frame(outer, bg="#1C2733", padx=8, pady=5, cursor="hand2")
        lbl_update = tk.Label(
            update_banner,
            text="",
            bg="#1C2733",
            fg="#55B8FF",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        lbl_update.pack(fill=tk.X)

        def _on_update_banner_click(_e) -> None:
            _hide()
            threading.Thread(target=self._on_show, daemon=True).start()

        update_banner.bind("<Button-1>", _on_update_banner_click)
        lbl_update.bind("<Button-1>", _on_update_banner_click)

        sep_top = tk.Frame(outer, bg=BORDER, height=1)
        sep_top.pack(fill=tk.X, pady=(4, 5))

        def _hide() -> None:
            root.withdraw()

        def _make_row(icon_key: str, title: str, fg_color: str, callback: Callable[[], None]) -> tk.Label:
            row = tk.Frame(outer, bg=CARD_BG, padx=8, pady=7, cursor="hand2")
            row.pack(fill=tk.X, pady=1)

            ic = tk.Label(row, image=icons[icon_key], bg=CARD_BG)
            ic.pack(side=tk.LEFT, padx=(0, 9))
            tx = tk.Label(row, text=title, bg=CARD_BG, fg=fg_color, font=("Segoe UI", 9))
            tx.pack(side=tk.LEFT, fill=tk.X)

            def _enter(_e) -> None:
                row.configure(bg=CARD_HOVER)
                ic.configure(bg=CARD_HOVER)
                tx.configure(bg=CARD_HOVER)

            def _leave(_e) -> None:
                row.configure(bg=CARD_BG)
                ic.configure(bg=CARD_BG)
                tx.configure(bg=CARD_BG)

            def _click(_e) -> None:
                _hide()
                threading.Thread(target=callback, daemon=True).start()

            for w in (row, ic, tx):
                w.bind("<Enter>", _enter)
                w.bind("<Leave>", _leave)
                w.bind("<Button-1>", _click)
            return tx

        _make_row("open", "Открыть Компаньона", TEXT_MAIN, self._on_show)
        lbl_toggle = (
            _make_row("toggle", "Запустить Claude", TEXT_MAIN, self._on_toggle)
            if self._on_toggle is not None
            else None
        )
        _make_row("billing", "Аккаунт и подписка", TEXT_MAIN, self._on_billing)
        tk.Frame(outer, bg=BORDER, height=1).pack(fill=tk.X, pady=(5, 4))
        _make_row("quit", "Закрыть Компаньона (Выход)", DANGER, self._on_quit)

        root.bind("<FocusOut>", lambda _e: _hide())
        root.bind("<Escape>", lambda _e: _hide())

        def _poll() -> None:
            try:
                while True:
                    cmd, payload = self._cmd_queue.get_nowait()
                    if cmd == "stop":
                        root.destroy()
                        return
                    if cmd == "popup":
                        x, y, state, status_line, has_update, update_label = payload  # type: ignore[misc]
                        if state == "active":
                            dot_canvas.itemconfigure(dot_id, fill=GREEN)
                            lbl_status.configure(text=status_line, fg=GREEN)
                            if lbl_toggle is not None:
                                lbl_toggle.configure(text="Усыпить Claude и туннель")
                        elif state == "claude_closed":
                            dot_canvas.itemconfigure(dot_id, fill=AMBER)
                            lbl_status.configure(text="Claude закрыт", fg=AMBER)
                            if lbl_toggle is not None:
                                lbl_toggle.configure(text="Открыть Claude снова")
                        else:
                            dot_canvas.itemconfigure(dot_id, fill=TEXT_MUTED)
                            lbl_status.configure(text=status_line, fg=TEXT_MUTED)
                            if lbl_toggle is not None:
                                lbl_toggle.configure(text="Запустить Claude")

                        if has_update:
                            lbl_update.configure(
                                text=f"Доступен Claude {update_label or 'new'} · открой"
                            )
                            update_banner.pack(fill=tk.X, before=sep_top, pady=(2, 4))
                        else:
                            update_banner.pack_forget()

                        # Query cursor right inside this Per-Monitor-DPI-V2 thread & place via Win32
                        cur = wintypes.POINT()
                        ctypes.windll.user32.GetCursorPos(ctypes.byref(cur))
                        cx = int(cur.x) if (cur.x or cur.y) else int(x)
                        cy = int(cur.y) if (cur.x or cur.y) else int(y)

                        root.geometry("+30000+30000")
                        root.deiconify()
                        root.update_idletasks()
                        hwnd = int(root.wm_frame(), 16)
                        _position_popup_near_tray(hwnd, cx, cy)
                        root.focus_force()
            except queue.Empty:
                pass
            root.after(40, _poll)

        root.after(40, _poll)
        root.mainloop()
