"""Entry point for Claude Companion on macOS (pywebview Cocoa/WebKit + Menu Bar)."""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import threading
from pathlib import Path

if getattr(sys, "frozen", False):
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and (Path(meipass) / "ui" / "index.html").exists():
        ROOT_DIR = Path(meipass)
    else:
        exe_parent = Path(sys.executable).resolve().parent
        res_dir = exe_parent.parent / "Resources"
        ROOT_DIR = res_dir if (res_dir / "ui" / "index.html").exists() else exe_parent
else:
    ROOT_DIR = Path(__file__).resolve().parent
    SRC_DIR = ROOT_DIR / "src"
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

os.environ.pop("PYTHONHOME", None)

import webview  # noqa: E402

from claude_companion import APP_NAME  # noqa: E402
from claude_companion.bridge import CompanionBridge  # noqa: E402
from claude_companion.core.config import get_app_support_dir  # noqa: E402
from claude_companion.tray import TrayController  # noqa: E402


def _acquire_single_instance_lock():
    support_dir = get_app_support_dir()
    support_dir.mkdir(parents=True, exist_ok=True)
    lock_file = open(support_dir / "instance.lock", "w", encoding="utf-8")
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        subprocess.run(
            [
                "/usr/bin/osascript",
                "-e",
                f'display dialog "{APP_NAME} уже запущен! Проверь значок Антропика в верхней строке меню (Menu Bar)." '
                f'with title "{APP_NAME}" buttons {{"OK"}} default button "OK"',
            ],
            capture_output=True,
        )
        sys.exit(0)
    return lock_file


def main() -> None:
    _lock_handle = _acquire_single_instance_lock()  # kept open for process lifetime
    ui_index = ROOT_DIR / "ui" / "index.html"
    bridge = CompanionBridge()
    quitting = {"flag": False}

    window = webview.create_window(
        title=APP_NAME,
        url=ui_index.as_uri(),
        js_api=bridge,
        width=408,
        height=672,
        resizable=False,
        background_color="#1A1916",
    )

    def on_show() -> None:
        try:
            window.show()
            window.restore()
            from AppKit import NSApp  # type: ignore[import-not-found]

            NSApp.activateIgnoringOtherApps_(True)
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
        try:
            window.hide()
        except Exception:
            pass
        tray.notify(APP_NAME, "Свёрнуто в Menu Bar (сверху у часов). Для выхода выбери «Выход» в меню иконки.")
        return False

    window.events.closing += on_closing

    def on_started() -> None:
        tray.start()
        bridge.attach(window, tray)

    webview.start(func=on_started, debug=False)


if __name__ == "__main__":
    main()
