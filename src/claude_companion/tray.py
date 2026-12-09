"""Native macOS Menu Bar (NSStatusBar) controller with Retina Anthropic mascot icon
and macOS Notification Center alerts.

All AppKit operations are dispatched safely onto the Cocoa main thread via
PyObjCTools.AppHelper.callAfter so pywebview's Cocoa runloop never experiences
thread-affinity crashes.
"""

from __future__ import annotations

import io
import subprocess
import threading
from typing import Any, Callable, Optional

from PIL import Image, ImageDraw

from . import APP_NAME


def draw_mascot_head_image(state: str, has_update: bool = False, size: int = 128) -> Image.Image:
    """Draw the Anthropic mascot head with top tuft, status dot & optional update badge."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    body_fill = "#D97757" if state in ("active", "claude_closed") else "#9E563E"
    d.ellipse((s * 0.41, s * 0.04, s * 0.59, s * 0.22), fill=body_fill)

    d.rounded_rectangle(
        (int(s * 0.08), int(s * 0.14), int(s * 0.92), int(s * 0.92)),
        radius=int(s * 0.24),
        fill=body_fill,
        outline="#1A1916",
        width=max(2, int(s * 0.025)),
    )

    if state == "active":
        d.ellipse((s * 0.25, s * 0.38, s * 0.41, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.31, s * 0.41, s * 0.38, s * 0.48), fill="#F3EFE6")
        d.ellipse((s * 0.59, s * 0.38, s * 0.75, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.65, s * 0.41, s * 0.72, s * 0.48), fill="#F3EFE6")
        d.arc(
            (s * 0.35, s * 0.52, s * 0.65, s * 0.76),
            start=18,
            end=162,
            fill="#1A1916",
            width=max(3, int(s * 0.045)),
        )
        d.ellipse(
            (s * 0.68, s * 0.68, s * 0.98, s * 0.98),
            fill="#65B883",
            outline="#1A1916",
            width=max(2, int(s * 0.03)),
        )
    elif state == "claude_closed":
        d.ellipse((s * 0.25, s * 0.40, s * 0.40, s * 0.56), fill="#1A1916")
        d.ellipse((s * 0.60, s * 0.40, s * 0.75, s * 0.56), fill="#1A1916")
        d.line(
            (s * 0.38, s * 0.70, s * 0.62, s * 0.70),
            fill="#1A1916",
            width=max(3, int(s * 0.045)),
        )
        d.ellipse(
            (s * 0.66, s * 0.66, s * 0.98, s * 0.98),
            fill="#E5A93C",
            outline="#1A1916",
            width=max(2, int(s * 0.03)),
        )
    else:
        d.arc(
            (s * 0.23, s * 0.42, s * 0.43, s * 0.58),
            start=15,
            end=165,
            fill="#1A1916",
            width=max(3, int(s * 0.045)),
        )
        d.arc(
            (s * 0.57, s * 0.42, s * 0.77, s * 0.58),
            start=15,
            end=165,
            fill="#1A1916",
            width=max(3, int(s * 0.045)),
        )
        d.ellipse((s * 0.46, s * 0.67, s * 0.54, s * 0.75), fill="#1A1916")

    if has_update:
        d.ellipse(
            (s * 0.66, s * 0.02, s * 0.98, s * 0.34),
            fill="#55B8FF",
            outline="#1A1916",
            width=max(2, int(s * 0.03)),
        )

    return img


class TrayController:
    """macOS Menu Bar status item backed by Cocoa NSStatusBar."""

    def __init__(
        self,
        on_show: Callable[[], None],
        on_toggle: Callable[[], None],
        on_billing: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_show = on_show
        self._on_toggle = on_toggle
        self._on_billing = on_billing
        self._on_quit = on_quit

        self._state = "sleeping"
        self._status_line = "Claude спит"
        self._has_update = False
        self._update_label = ""

        self._status_item: Any = None
        self._delegate: Any = None
        self._status_menu_item: Any = None
        self._update_menu_item: Any = None
        self._toggle_menu_item: Any = None

    def start(self) -> None:
        try:
            from PyObjCTools import AppHelper  # type: ignore[import-not-found]

            AppHelper.callAfter(self._setup_on_main_thread)
        except Exception:
            pass

    def _setup_on_main_thread(self) -> None:
        try:
            import objc  # type: ignore[import-not-found]
            from AppKit import (  # type: ignore[import-not-found]
                NSMenu,
                NSMenuItem,
                NSObject,
                NSStatusBar,
                NSVariableStatusItemLength,
            )

            tray_ref = self

            class _MenuTarget(NSObject):
                def showWindow_(self, _sender: Any) -> None:
                    tray_ref._on_show()

                def toggleTunnel_(self, _sender: Any) -> None:
                    tray_ref._on_toggle()

                def openBilling_(self, _sender: Any) -> None:
                    tray_ref._on_billing()

                def quitApp_(self, _sender: Any) -> None:
                    tray_ref._on_quit()

            self._delegate = _MenuTarget.alloc().init()
            bar = NSStatusBar.systemStatusBar()
            item = bar.statusItemWithLength_(NSVariableStatusItemLength)
            self._status_item = item

            menu = NSMenu.alloc().init()
            menu.setAutoenablesItems_(False)

            status_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                f"{APP_NAME} — {self._status_line}", None, ""
            )
            status_mi.setEnabled_(False)
            menu.addItem_(status_mi)
            self._status_menu_item = status_mi

            upd_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Доступно обновление Claude", "showWindow:", ""
            )
            upd_mi.setTarget_(self._delegate)
            upd_mi.setHidden_(True)
            menu.addItem_(upd_mi)
            self._update_menu_item = upd_mi

            menu.addItem_(NSMenuItem.separatorItem())

            show_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Открыть окно Companion", "showWindow:", ""
            )
            show_mi.setTarget_(self._delegate)
            menu.addItem_(show_mi)

            toggle_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Запустить Claude через туннель", "toggleTunnel:", ""
            )
            toggle_mi.setTarget_(self._delegate)
            menu.addItem_(toggle_mi)
            self._toggle_menu_item = toggle_mi

            bill_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Защищённый браузер (вход / оплата)", "openBilling:", ""
            )
            bill_mi.setTarget_(self._delegate)
            menu.addItem_(bill_mi)

            menu.addItem_(NSMenuItem.separatorItem())

            quit_mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Выход", "quitApp:", "q"
            )
            quit_mi.setTarget_(self._delegate)
            menu.addItem_(quit_mi)

            item.setMenu_(menu)
            self._refresh_visuals_on_main_thread()
            _ = objc  # keep module reference
        except Exception:
            pass

    def _build_nsimage(self, state: str, has_update: bool) -> Optional[Any]:
        try:
            from AppKit import NSImage  # type: ignore[import-not-found]
            from Foundation import NSData, NSSize  # type: ignore[import-not-found]

            pil_img = draw_mascot_head_image(state, has_update=has_update, size=88)
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            raw = buf.getvalue()
            data = NSData.dataWithBytes_length_(raw, len(raw))
            ns_img = NSImage.alloc().initWithData_(data)
            if ns_img is not None:
                ns_img.setSize_(NSSize(19.0, 19.0))
                ns_img.setTemplate_(False)
            return ns_img
        except Exception:
            return None

    def _refresh_visuals_on_main_thread(self) -> None:
        if self._status_item is None:
            return
        try:
            ns_img = self._build_nsimage(self._state, self._has_update)
            btn = self._status_item.button()
            if btn is not None and ns_img is not None:
                btn.setImage_(ns_img)
                btn.setToolTip_(f"{APP_NAME} — {self._status_line}")

            if self._status_menu_item is not None:
                self._status_menu_item.setTitle_(f"{APP_NAME} · {self._status_line}")

            if self._toggle_menu_item is not None:
                label = (
                    "Усыпить туннель и закрыть Claude"
                    if self._state == "active"
                    else "Запустить Claude через туннель"
                )
                self._toggle_menu_item.setTitle_(label)

            if self._update_menu_item is not None:
                if self._has_update:
                    ver = f" {self._update_label}" if self._update_label else ""
                    self._update_menu_item.setTitle_(f"⬇ Доступен Claude{ver} — открыть")
                    self._update_menu_item.setHidden_(False)
                else:
                    self._update_menu_item.setHidden_(True)
        except Exception:
            pass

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
        try:
            from PyObjCTools import AppHelper  # type: ignore[import-not-found]

            AppHelper.callAfter(self._refresh_visuals_on_main_thread)
        except Exception:
            pass

    def notify(self, title: str, message: str) -> None:
        """Display a native macOS Notification Center banner without blocking."""

        def _send() -> None:
            safe_t = title.replace("\\", "\\\\").replace('"', '\\"')
            safe_m = message.replace("\\", "\\\\").replace('"', '\\"')
            script = f'display notification "{safe_m}" with title "{safe_t}"'
            try:
                subprocess.run(
                    ["/usr/bin/osascript", "-e", script],
                    capture_output=True,
                    timeout=4,
                )
            except Exception:
                pass

        threading.Thread(target=_send, daemon=True).start()

    def stop(self) -> None:
        if self._status_item is None:
            return
        try:
            from AppKit import NSStatusBar  # type: ignore[import-not-found]
            from PyObjCTools import AppHelper  # type: ignore[import-not-found]

            item = self._status_item
            self._status_item = None
            AppHelper.callAfter(lambda: NSStatusBar.systemStatusBar().removeStatusItem_(item))
        except Exception:
            pass
