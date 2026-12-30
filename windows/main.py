"""Entry point for Claude Companion (pywebview + Windows System Tray)."""

from __future__ import annotations

import ctypes
import os
import sys
import threading
from pathlib import Path

# Ensure src/ is importable and bundled ui/ works both in dev and PyInstaller --onefile
if getattr(sys, "frozen", False):
    ROOT_DIR = Path(sys._MEIPASS)  # type: ignore[attr-defined]
else:
    ROOT_DIR = Path(__file__).resolve().parent
    SRC_DIR = ROOT_DIR / "src"
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

os.environ.pop("PYTHONHOME", None)

import webview  # noqa: E402

from claude_companion import APP_NAME  # noqa: E402
from claude_companion.bridge import CompanionBridge  # noqa: E402
from claude_companion.tray import TrayController  # noqa: E402


def _acquire_single_instance_mutex():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, "Local\\ClaudeCompanionSingleInstanceMutex")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(
            0,
            "Claude Companion уже запущен!\nПроверь значок в системном трее (справа внизу у часов).",
            APP_NAME,
            0x00000040,
        )
        sys.exit(0)
    return mutex


def main() -> None:
    _mutex = _acquire_single_instance_mutex()  # keep reference alive for process lifetime
    ui_index = ROOT_DIR / "ui" / "index.html"
    bridge = CompanionBridge()
    quitting = {"flag": False}

    window = webview.create_window(
        title=APP_NAME,
        url=ui_index.as_uri(),
        js_api=bridge,
        width=408,
        height=524,
        resizable=False,
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color="#1D1916",
    )

    def on_show() -> None:
        try:
            window.show()
            window.restore()
        except Exception:
            pass

    def on_toggle_from_tray() -> None:
        threading.Thread(target=bridge.toggle_companion, daemon=True).start()

    def on_billing_from_tray() -> None:
        threading.Thread(target=bridge.open_billing_browser, daemon=True).start()

    def on_quit() -> None:
        quitting["flag"] = True
        try:
            bridge.shutdown()
        except Exception:
            pass
        try:
            tray.stop()
        except Exception:
            pass
        os._exit(0)

    tray = TrayController(
        on_show=on_show,
        on_toggle=on_toggle_from_tray,
        on_billing=on_billing_from_tray,
        on_quit=on_quit,
    )

    def on_closing() -> bool:
        if quitting["flag"]:
            return True
        # Minimize to system tray instead of closing
        try:
            window.hide()
        except Exception:
            pass
        tray.notify(APP_NAME, "Свёрнуто в трей. Для полного выхода нажми ПКМ по иконке → Выход.")
        return False

    window.events.closing += on_closing

    def on_started() -> None:
        tray.start()
        bridge.attach(window, tray)

    webview.start(func=on_started, gui="edgechromium", debug=False)


if __name__ == "__main__":
    main()
