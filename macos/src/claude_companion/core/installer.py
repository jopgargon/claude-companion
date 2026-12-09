"""Download, version check, and DMG installer for Claude.app on macOS strictly via local proxy."""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .firewall import build_killswitch_shell_script, find_claude_install_exe, run_elevated_shell

CLAUDE_MAC_DMG_URL = "https://claude.ai/api/desktop/darwin/universal/dmg/latest/redirect"
CLAUDE_MAC_RELEASES_JSON = "https://downloads.claude.ai/releases/darwin/universal/RELEASES.json"
ALLOWED_DOWNLOAD_HOSTS = ("downloads.claude.ai", "storage.googleapis.com", "claude.ai")
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
)
CHUNK_SIZE = 262_144
MAX_DOWNLOAD_ATTEMPTS = 5


def _find_claude_app_bundle() -> Optional[Path]:
    for candidate in (
        Path("/Applications/Claude.app"),
        Path.home() / "Applications" / "Claude.app",
    ):
        if (candidate / "Contents" / "MacOS" / "Claude").exists():
            return candidate
    exe = find_claude_install_exe()
    if exe:
        return Path(exe).parent.parent.parent
    return None


def is_claude_installed() -> bool:
    return _find_claude_app_bundle() is not None


def get_installed_claude_version() -> str:
    bundle = _find_claude_app_bundle()
    if not bundle:
        return ""
    plist_path = bundle / "Contents" / "Info.plist"
    if not plist_path.exists():
        return ""
    try:
        with open(plist_path, "rb") as f:
            data = plistlib.load(f)
        return str(data.get("CFBundleShortVersionString") or data.get("CFBundleVersion") or "").strip()
    except Exception:
        return ""


def _extract_version_from_string(text: str) -> str:
    patterns = (
        r"/releases/darwin/universal/(\d+\.\d+\.\d+)/",
        r"Claude[-_](\d+\.\d+\.\d+)",
        r"(\d+\.\d+\.\d+)",
    )
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1)
    return ""


def _version_tuple(ver: str) -> tuple[int, ...]:
    nums = [int(p) for p in re.findall(r"\d+", ver)]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


def check_claude_update(local_port: int) -> dict[str, object]:
    """Check if a newer Claude.app DMG release is available strictly via local proxy."""
    installed = get_installed_claude_version()
    proxy_url = f"http://127.0.0.1:{local_port}"
    proxy_handler = urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})

    candidates: list[tuple[tuple[int, ...], str, str]] = []

    # Source 1: Official RELEASES.json feed on downloads.claude.ai
    try:
        opener = urllib.request.build_opener(proxy_handler)
        req = urllib.request.Request(
            CLAUDE_MAC_RELEASES_JSON,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        with opener.open(req, timeout=12) as resp:
            payload = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
        if isinstance(payload, dict):
            cur_ver = str(payload.get("currentRelease") or "").strip()
            dl_url = ""
            for rel in payload.get("releases") or []:
                if isinstance(rel, dict) and str(rel.get("version") or "") == cur_ver:
                    upd_to = rel.get("updateTo") or {}
                    if isinstance(upd_to, dict):
                        u = str(upd_to.get("url") or "").strip()
                        if u.lower().endswith(".dmg"):
                            dl_url = u
                            break
            if cur_ver:
                candidates.append((_version_tuple(cur_ver), cur_ver, dl_url or CLAUDE_MAC_DMG_URL))
    except Exception:
        pass

    # Source 2: Direct DMG redirect Location header
    opener_no_redir = urllib.request.build_opener(proxy_handler, _NoRedirectHandler())
    location = ""
    try:
        req = urllib.request.Request(CLAUDE_MAC_DMG_URL, method="HEAD", headers={"User-Agent": USER_AGENT})
        with opener_no_redir.open(req, timeout=15) as resp:
            location = resp.headers.get("Location", "") or resp.geturl()
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308):
            location = exc.headers.get("Location", "")
    except Exception:
        pass

    redir_ver = _extract_version_from_string(location)
    if redir_ver:
        dl = location if location.startswith("https://") else CLAUDE_MAC_DMG_URL
        candidates.append((_version_tuple(redir_ver), redir_ver, dl))

    if not candidates:
        return {
            "ok": False,
            "installed_version": installed,
            "latest_version": "",
            "download_url": "",
            "update_available": False,
            "error": "Не удалось проверить обновления через туннель",
        }

    candidates.sort(key=lambda item: item[0], reverse=True)
    best_tuple, best_ver, best_url = candidates[0]
    update_avail = bool(best_ver and (not installed or best_tuple > _version_tuple(installed)))
    return {
        "ok": True,
        "installed_version": installed,
        "latest_version": best_ver,
        "download_url": best_url,
        "update_available": update_avail,
    }


def download_and_install_claude(
    local_port: int,
    package_family_name: str = "",
    on_progress: Optional[Callable[[str, int], None]] = None,
    preferred_url: str = "",
) -> None:
    """Download Claude.dmg strictly through 127.0.0.1:<local_port>, mount, install to /Applications, and refresh shield."""
    _ = package_family_name
    proxy_url = f"http://127.0.0.1:{local_port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))

    tmp_dir = Path(tempfile.gettempdir())
    dmg_path = tmp_dir / f"Claude_Universal_{os.getpid()}.dmg"
    mnt_dir = Path(tempfile.mkdtemp(prefix="claude_dmg_mnt_"))

    if on_progress:
        on_progress("Подключаюсь к серверу загрузки через туннель...", 2)

    valid_pref = any(preferred_url.startswith(f"https://{h}/") for h in ALLOWED_DOWNLOAD_HOSTS) and (
        ".dmg" in preferred_url.lower() or "/redirect" in preferred_url.lower()
    )
    target_url = preferred_url if valid_pref else CLAUDE_MAC_DMG_URL

    mounted = False
    try:
        expected_total = 0
        last_err: Optional[Exception] = None

        for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
            existing_bytes = dmg_path.stat().st_size if dmg_path.exists() else 0
            headers = {"User-Agent": USER_AGENT}
            if existing_bytes > 0:
                headers["Range"] = f"bytes={existing_bytes}-"

            req = urllib.request.Request(target_url, headers=headers)
            try:
                with opener.open(req, timeout=40) as resp:
                    final_url = resp.geturl()
                    if final_url:
                        target_url = final_url

                    status = getattr(resp, "status", 200)
                    if status == 206 and existing_bytes > 0:
                        mode = "ab"
                        downloaded = existing_bytes
                    else:
                        mode = "wb"
                        downloaded = 0
                        cl = resp.headers.get("Content-Length")
                        if cl and cl.isdigit():
                            expected_total = int(cl)

                    if expected_total == 0:
                        cr = resp.headers.get("Content-Range", "")
                        if "/" in cr:
                            tot_part = cr.rsplit("/", 1)[-1].strip()
                            if tot_part.isdigit():
                                expected_total = int(tot_part)

                    last_emit = 0.0
                    with open(dmg_path, mode) as out_f:
                        while True:
                            chunk = resp.read(CHUNK_SIZE)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            downloaded += len(chunk)

                            now = time.monotonic()
                            if on_progress and (now - last_emit >= 0.18):
                                last_emit = now
                                mb = downloaded / (1024 * 1024)
                                if expected_total > 0:
                                    pct = min(88, max(3, int((downloaded / expected_total) * 85) + 2))
                                    tot_mb = expected_total / (1024 * 1024)
                                    on_progress(f"Скачиваю Claude.dmg: {mb:.1f} / {tot_mb:.1f} МБ", pct)
                                else:
                                    on_progress(f"Скачиваю Claude.dmg: {mb:.1f} МБ...", 50)

                    if expected_total > 0 and downloaded < expected_total:
                        raise IOError(f"Поток оборвался на {downloaded} из {expected_total} байт")

                    last_err = None
                    break
            except urllib.error.HTTPError as exc:
                if exc.code == 416 and expected_total > 0 and existing_bytes >= expected_total:
                    last_err = None
                    break
                if exc.code == 416:
                    dmg_path.unlink(missing_ok=True)
                if exc.code in (403, 404, 410) and target_url != CLAUDE_MAC_DMG_URL:
                    dmg_path.unlink(missing_ok=True)
                    target_url = CLAUDE_MAC_DMG_URL
                    expected_total = 0
                last_err = exc
            except Exception as exc:
                last_err = exc

            if attempt < MAX_DOWNLOAD_ATTEMPTS:
                cur_mb = (dmg_path.stat().st_size / (1024 * 1024)) if dmg_path.exists() else 0.0
                if on_progress:
                    on_progress(
                        f"Туннель моргнул — докачиваю с {cur_mb:.1f} МБ (попытка {attempt + 1}/{MAX_DOWNLOAD_ATTEMPTS})...",
                        45,
                    )
                time.sleep(1.5)

        if last_err is not None:
            raise RuntimeError(f"Не удалось скачать Claude.dmg через туннель: {last_err}")

        if not dmg_path.exists() or dmg_path.stat().st_size < 5_000_000:
            raise RuntimeError("Скачанный образ Claude.dmg повреждён.")

        if on_progress:
            on_progress("Монтирую образ Claude.dmg...", 91)

        attach_res = subprocess.run(
            ["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mnt_dir), str(dmg_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if attach_res.returncode != 0:
            raise RuntimeError(f"Не удалось смонтировать DMG: {attach_res.stderr.strip()}")
        mounted = True

        src_app = mnt_dir / "Claude.app"
        if not src_app.exists():
            raise RuntimeError("Внутри DMG не найден пакет Claude.app.")

        if on_progress:
            on_progress("Подтверди пароль/Touch ID для установки Claude.app и обновления щита...", 95)

        install_and_shield_script = f"""
rm -rf "/Applications/Claude.app"
/usr/bin/ditto "{src_app}" "/Applications/Claude.app"
/usr/bin/xattr -dr com.apple.quarantine "/Applications/Claude.app" >/dev/null 2>&1 || true
{build_killswitch_shell_script()}
"""
        ok, msg = run_elevated_shell(install_and_shield_script)
        if not ok:
            raise RuntimeError(msg)

        if on_progress:
            on_progress("Установка Claude.app завершена!", 100)
    finally:
        if mounted:
            subprocess.run(["/usr/bin/hdiutil", "detach", "-force", str(mnt_dir)], capture_output=True)
        shutil.rmtree(mnt_dir, ignore_errors=True)
        dmg_path.unlink(missing_ok=True)
