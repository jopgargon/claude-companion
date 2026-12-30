"""Proxy-isolated resumable downloader and elevated MSIX installer for Claude Desktop.

Downloads the official full offline Claude.msix package strictly through our
local loopback proxy (127.0.0.1:<local_port>) with automatic retries and HTTP
Range resume (resilient against transient drops on residential/purchased proxies),
then installs via UAC and refreshes Firewall + hosts shield in the same session.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .firewall import build_killswitch_ps_lines, run_elevated_powershell
from .launcher import _candidate_executables

CLAUDE_OFFLINE_MSIX_URL = "https://claude.ai/api/desktop/win32/x64/offline/latest/redirect"
CLAUDE_MSIX_LATEST_JSON = "https://api.anthropic.com/api/desktop/win32/x64/msix/latest"
CLAUDE_MSIX_UPDATE_FEED = (
    "https://api.anthropic.com/api/desktop/win32/x64/msix/update"
    "?device_id=00000000-0000-0000-0000-000000000000&version=0.1.0"
)
ALLOWED_DOWNLOAD_HOSTS = ("downloads.claude.ai", "claude.ai")
CHUNK_SIZE = 131072  # 128 KB
MAX_DOWNLOAD_ATTEMPTS = 6
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def is_claude_installed() -> bool:
    """Return True if Claude Desktop executable or MSIX alias is present on this PC."""
    return len(_candidate_executables()) > 0


def get_installed_claude_version() -> str:
    """Return installed MSIX package version (e.g. '6.28899.6.0') or empty string."""
    cmd = "$p = Get-AppxPackage -Name '*Claude*' | Select-Object -First 1; if ($p) { $p.Version }"
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return res.stdout.strip()
    except Exception:
        return ""


def _norm_ver(ver: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", ver)]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


def _extract_version(text: str) -> str:
    m = re.search(r"(\d+\.\d+\.\d+(?:\.\d+)?)", text)
    return m.group(1) if m else ""


def _probe_msix_latest_json(opener: urllib.request.OpenerDirector) -> tuple[str, str]:
    """Query Anthropic's clean JSON endpoint /api/desktop/win32/x64/msix/latest (not gated by Cloudflare)."""
    req = urllib.request.Request(
        CLAUDE_MSIX_LATEST_JSON,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read(32768).decode("utf-8", errors="replace")
        data = json.loads(raw)
        if isinstance(data, dict):
            ver = str(data.get("version") or "").strip()
            url = str(data.get("url") or "").strip()
            if url.startswith("https://downloads.claude.ai/") and url.lower().endswith(".msix"):
                return ver or _extract_version(url), url
    except Exception:
        pass
    return "", ""


def _probe_msix_feed(opener: urllib.request.OpenerDirector) -> tuple[str, str]:
    """Query Anthropic's official MSIX update feed via proxy and return (version, msix_url)."""
    req = urllib.request.Request(
        CLAUDE_MSIX_UPDATE_FEED,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/xml, */*"},
    )
    try:
        with opener.open(req, timeout=15) as resp:
            body = resp.read(32768).decode("utf-8", errors="replace")
    except Exception:
        return "", ""

    url_match = re.search(r"https://downloads\.claude\.ai/[^\s\"'<>]+\.msix", body)
    dl_url = url_match.group(0) if url_match else ""
    ver = _extract_version(dl_url) or _extract_version(body)
    return ver, dl_url


def _probe_offline_redirect(opener: urllib.request.OpenerDirector) -> tuple[str, str]:
    """Fallback probe via offline/latest/redirect headers without downloading body."""
    req = urllib.request.Request(
        CLAUDE_OFFLINE_MSIX_URL,
        headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
    )
    with opener.open(req, timeout=15) as resp:
        final_url = resp.geturl() or ""
        disp = resp.headers.get("Content-Disposition", "")
    ver = _extract_version(f"{disp} {final_url}")
    dl_url = final_url if final_url.startswith("https://downloads.claude.ai/") and ".msix" in final_url else ""
    return ver, dl_url


def check_claude_update(local_port: int) -> dict[str, object]:
    """Check latest Claude MSIX version through local proxy without downloading the body."""
    installed = get_installed_claude_version()
    proxy_url = f"http://127.0.0.1:{local_port}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )

    latest_ver, latest_url = _probe_msix_latest_json(opener)
    feed_ver, feed_url = _probe_msix_feed(opener)
    redir_ver, redir_url = "", ""
    probe_err = ""
    if not latest_url and not feed_url:
        try:
            redir_ver, redir_url = _probe_offline_redirect(opener)
        except Exception as exc:
            probe_err = str(exc)

    candidates: list[tuple[tuple[int, ...], str, str]] = []
    for v, u in ((latest_ver, latest_url), (feed_ver, feed_url), (redir_ver, redir_url)):
        if v:
            candidates.append((_norm_ver(v), v, u))

    if not candidates:
        return {
            "ok": False,
            "installed_version": installed,
            "latest_version": "",
            "download_url": "",
            "update_available": False,
            "error": probe_err or "Не удалось получить версию обновления",
        }

    candidates.sort(key=lambda item: (item[0], bool(item[2])), reverse=True)
    _, latest, dl_url = candidates[0]

    if not installed:
        return {
            "ok": True,
            "installed_version": "",
            "latest_version": latest,
            "download_url": dl_url,
            "update_available": True,
        }

    has_update = bool(latest and _norm_ver(latest) > _norm_ver(installed))
    return {
        "ok": True,
        "installed_version": installed,
        "latest_version": latest,
        "download_url": dl_url,
        "update_available": has_update,
    }


def download_and_install_claude(
    local_port: int,
    package_family_name: str,
    on_progress: Optional[Callable[[str, int], None]] = None,
    preferred_url: str = "",
) -> None:
    """Download offline Claude.msix through 127.0.0.1:<local_port> with resume and install via UAC."""
    proxy_url = f"http://127.0.0.1:{local_port}"
    proxy_handler = urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    opener = urllib.request.build_opener(proxy_handler)

    tmp_dir = Path(tempfile.gettempdir())
    msix_path = tmp_dir / f"Claude_Offline_{os.getpid()}.msix"

    if on_progress:
        on_progress("Подключаюсь к серверу загрузки через прокси...", 2)

    valid_preferred = any(preferred_url.startswith(f"https://{h}/") for h in ALLOWED_DOWNLOAD_HOSTS)
    target_url = preferred_url if valid_preferred else ""
    if not target_url:
        # Resolve direct CDN downloads.claude.ai URL via API first (avoids Cloudflare 403 on claude.ai redirect)
        _, api_url = _probe_msix_latest_json(opener)
        if not api_url:
            _, api_url = _probe_msix_feed(opener)
        target_url = api_url or CLAUDE_OFFLINE_MSIX_URL

    try:
        expected_total = 0
        last_err: Optional[Exception] = None

        for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
            existing_bytes = msix_path.stat().st_size if msix_path.exists() else 0
            headers = {"User-Agent": USER_AGENT}
            if existing_bytes > 0:
                headers["Range"] = f"bytes={existing_bytes}-"

            req = urllib.request.Request(target_url, headers=headers)
            try:
                with opener.open(req, timeout=40) as resp:
                    # Cache direct CDN URL after initial 302 redirect so Range requests hit CDN directly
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
                        content_len = resp.headers.get("Content-Length")
                        if content_len and content_len.isdigit():
                            expected_total = int(content_len)

                    if expected_total == 0:
                        cr = resp.headers.get("Content-Range", "")
                        if "/" in cr:
                            tot_part = cr.rsplit("/", 1)[-1].strip()
                            if tot_part.isdigit():
                                expected_total = int(tot_part)

                    last_emit = 0.0
                    with open(msix_path, mode) as out_f:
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
                                    pct = min(90, max(3, int((downloaded / expected_total) * 88) + 2))
                                    total_mb = expected_total / (1024 * 1024)
                                    on_progress(f"Скачиваю Claude: {mb:.1f} / {total_mb:.1f} МБ", pct)
                                else:
                                    on_progress(f"Скачиваю Claude: {mb:.1f} МБ...", 50)

                    # Verify full file arrived if Content-Length was known
                    if expected_total > 0 and downloaded < expected_total:
                        raise IOError(f"Поток оборвался на {downloaded} из {expected_total} байт")

                    last_err = None
                    break

            except urllib.error.HTTPError as exc:
                # 416 Range Not Satisfiable -> already fully downloaded or reset needed
                if exc.code == 416 and expected_total > 0 and existing_bytes >= expected_total:
                    last_err = None
                    break
                if exc.code == 416:
                    msix_path.unlink(missing_ok=True)
                if exc.code in (403, 404, 410) and target_url != CLAUDE_OFFLINE_MSIX_URL:
                    msix_path.unlink(missing_ok=True)
                    target_url = CLAUDE_OFFLINE_MSIX_URL
                    expected_total = 0
                last_err = exc
            except Exception as exc:
                last_err = exc

            if attempt < MAX_DOWNLOAD_ATTEMPTS:
                cur_mb = (msix_path.stat().st_size / (1024 * 1024)) if msix_path.exists() else 0.0
                if on_progress:
                    pct_keep = (
                        min(90, max(3, int((cur_mb * 1024 * 1024 / expected_total) * 88) + 2))
                        if expected_total > 0
                        else 10
                    )
                    on_progress(
                        f"Прокси моргнул — докачиваю с {cur_mb:.1f} МБ (попытка {attempt + 1}/{MAX_DOWNLOAD_ATTEMPTS})...",
                        pct_keep,
                    )
                time.sleep(1.6)

        if last_err is not None:
            raise RuntimeError(f"Не удалось скачать через прокси после {MAX_DOWNLOAD_ATTEMPTS} попыток: {last_err}")

        if not msix_path.exists() or msix_path.stat().st_size < 1_000_000:
            raise RuntimeError("Скачанный файл установщика повреждён или слишком мал.")

        if on_progress:
            on_progress("Подтверди UAC для установки пакета Claude...", 94)

        escaped = str(msix_path).replace("'", "''")
        ps_lines = [
            f"Add-AppxPackage -Path '{escaped}' -ForceApplicationShutdown",
            *build_killswitch_ps_lines(package_family_name),
        ]
        ok, msg = run_elevated_powershell(ps_lines)
        if not ok:
            raise RuntimeError(msg)

        if on_progress:
            on_progress("Установка завершена!", 100)
    finally:
        try:
            msix_path.unlink(missing_ok=True)
        except OSError:
            pass
