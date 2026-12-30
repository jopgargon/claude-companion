"""Persistent rotating diagnostic logger with automatic secret redaction.

Writes detailed runtime diagnostics (process tree snapshots, tunnel health,
firewall/hosts status, installer probes, and error tracebacks) to:
  %APPDATA%\\ClaudeProxyGuard\\companion.log
while automatically scrubbing VLESS UUIDs/keys and HTTP/SOCKS5 credentials
so users can safely copy and share logs for troubleshooting.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import platform
import re
import subprocess
import threading
import traceback
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional

from .. import APP_NAME, VERSION

MAX_LOG_BYTES = 1_500_000  # ~1.5 MB per file (1 backup kept)
MAX_MEMORY_LINES = 600

_VLESS_SECRET_RE = re.compile(r"(vless://)([^@\s]+)(@[^\s?#]+)(\?[^\s#]*)?", re.IGNORECASE)
_PROXY_URL_AUTH_RE = re.compile(r"((?:http|https|socks5|socks5h|socks)://)([^:@/\s]+):([^@/\s]+)@", re.IGNORECASE)
_COLON_FOUR_AUTH_RE = re.compile(
    r"\b(\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}):([^:\s]{1,64}):([^\s\"']{1,128})"
)


def redact_secrets(text: str) -> str:
    """Mask proxy passwords, VLESS UUIDs, and Reality public keys/shortIds in log strings."""
    if not text:
        return ""

    def _mask_vless(m: re.Match[str]) -> str:
        prefix, _uuid, hostpart, query = m.group(1), m.group(2), m.group(3), m.group(4) or ""
        if query:
            query = re.sub(r"([?&](?:pbk|sid)=)[^&#\s]+", r"\1***", query, flags=re.IGNORECASE)
        return f"{prefix}***{hostpart}{query}"

    out = _VLESS_SECRET_RE.sub(_mask_vless, text)
    out = _PROXY_URL_AUTH_RE.sub(r"\1\2:***@", out)
    out = _COLON_FOUR_AUTH_RE.sub(r"\1:***:***", out)
    return out


def get_log_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home())
    folder = Path(appdata) / "ClaudeProxyGuard"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return folder / "companion.log"


class DiagnosticLogger:
    """Thread-safe file + ring-buffer diagnostic logger."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._path = get_log_path()
        self._recent: deque[str] = deque(maxlen=MAX_MEMORY_LINES)
        self._load_tail_from_disk()
        self.info(
            "SESSION",
            f"=== Старт {APP_NAME} v{VERSION} | OS: {platform.platform()} | PID: {os.getpid()} ===",
        )

    @property
    def path(self) -> Path:
        return self._path

    def _load_tail_from_disk(self) -> None:
        try:
            if not self._path.exists():
                return
            raw = self._path.read_text(encoding="utf-8", errors="replace")
            for ln in raw.splitlines()[-MAX_MEMORY_LINES:]:
                self._recent.append(ln)
        except OSError:
            pass

    def _rotate_if_needed(self) -> None:
        try:
            if self._path.exists() and self._path.stat().st_size >= MAX_LOG_BYTES:
                bak = self._path.with_suffix(".old.log")
                bak.unlink(missing_ok=True)
                self._path.replace(bak)
        except OSError:
            pass

    def log(self, level: str, tag: str, message: str, detail: str = "") -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        lvl = level.upper().ljust(5)
        tg = tag.upper()
        body = redact_secrets(message.strip())
        if detail:
            det = redact_secrets(detail.strip()).replace("\r\n", " | ").replace("\n", " | ")
            line = f"[{ts}] [{lvl}] [{tg}] {body} — {det}"
        else:
            line = f"[{ts}] [{lvl}] [{tg}] {body}"

        with self._lock:
            self._recent.append(line)
            self._rotate_if_needed()
            try:
                with open(self._path, "a", encoding="utf-8", errors="replace") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def info(self, tag: str, message: str, detail: str = "") -> None:
        self.log("INFO", tag, message, detail)

    def ok(self, tag: str, message: str, detail: str = "") -> None:
        self.log("OK", tag, message, detail)

    def warn(self, tag: str, message: str, detail: str = "") -> None:
        self.log("WARN", tag, message, detail)

    def err(self, tag: str, message: str, detail: str = "") -> None:
        self.log("ERR", tag, message, detail)

    def exception(self, tag: str, message: str, exc: BaseException) -> None:
        tb = "".join(traceback.format_exception_only(type(exc), exc)).strip()
        self.log("ERR", tag, message, tb)

    def read_text(self, max_lines: int = 350) -> str:
        with self._lock:
            lines = list(self._recent)[-max_lines:]
        return "\n".join(lines)

    def clear(self) -> None:
        with self._lock:
            self._recent.clear()
            try:
                self._path.write_text("", encoding="utf-8")
            except OSError:
                pass
        self.info("LOG", "Журнал очищен пользователем")

    def open_in_explorer(self) -> None:
        """Open companion.log in Notepad or highlight it in Explorer."""
        try:
            if not self._path.exists():
                self._path.write_text("", encoding="utf-8")
            subprocess.Popen(
                ["notepad.exe", str(self._path)],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            try:
                os.startfile(str(self._path.parent))  # type: ignore[attr-defined]
            except Exception:
                pass

    def build_export_report(self, extra_header_lines: Optional[list[str]] = None) -> str:
        """Build a full self-contained, secret-redacted diagnostic report string."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        header = [
            "========================================================================",
            f"{APP_NAME} v{VERSION} — Диагностический отчёт",
            f"Сформирован: {now_str}",
            f"Система:     {platform.platform()} ({platform.machine()})",
            "Пароли прокси, VLESS UUID и ключи Reality автоматически скрыты (***).",
            "========================================================================",
        ]
        if extra_header_lines:
            header.append("--- Срез состояния на момент выгрузки ---")
            for ln in extra_header_lines:
                header.append(redact_secrets(ln))
            header.append("------------------------------------------------------------------------")
        header.append("--- Журнал событий (companion.log) ---")

        with self._lock:
            disk_lines: list[str] = []
            if self._path.exists():
                try:
                    raw = self._path.read_text(encoding="utf-8", errors="replace")
                    disk_lines = raw.splitlines()[-1500:]
                except OSError:
                    disk_lines = list(self._recent)
            else:
                disk_lines = list(self._recent)

        return "\n".join(header + disk_lines) + "\n"


def prompt_save_log_dialog(default_filename: str, content: str) -> tuple[bool, str]:
    """Open native Win32 GetSaveFileNameW dialog and save report to chosen .txt/.log path."""

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", ctypes.c_void_p),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    OFN_OVERWRITEPROMPT = 0x00000002
    OFN_NOCHANGEDIR = 0x00000008
    OFN_PATHMUSTEXIST = 0x00000800
    OFN_EXPLORER = 0x00080000

    desktop = Path(os.environ.get("USERPROFILE") or str(Path.home())) / "Desktop"
    init_dir = str(desktop if desktop.exists() else Path.home())

    buf = ctypes.create_unicode_buffer(default_filename, 1024)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = 0
    ofn.lpstrFilter = "Текстовый лог (*.txt)\0*.txt\0Файл журнала (*.log)\0*.log\0Все файлы (*.*)\0*.*\0\0"
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = 1024
    ofn.lpstrInitialDir = init_dir
    ofn.lpstrTitle = "Сохранить лог Claude Companion для отправки"
    ofn.Flags = OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR | OFN_EXPLORER
    ofn.lpstrDefExt = "txt"

    comdlg32 = ctypes.WinDLL("comdlg32", use_last_error=True)
    comdlg32.GetSaveFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    comdlg32.GetSaveFileNameW.restype = wintypes.BOOL

    if not comdlg32.GetSaveFileNameW(ctypes.byref(ofn)):
        return False, ""

    chosen = Path(buf.value)
    chosen.parent.mkdir(parents=True, exist_ok=True)
    chosen.write_text(content, encoding="utf-8")
    return True, str(chosen)


diag = DiagnosticLogger()
