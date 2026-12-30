"""Native Xray-core VLESS (XHTTP / SplitHTTP / TCP Vision / gRPC / WS + Reality / TLS) client controller.

Parses vless:// URIs and runs the bundled xray.exe binary headlessly (no console
window) bound strictly to 127.0.0.1:<local_port> as an HTTP/HTTPS proxy.
Automatically detects Xray-core v26+ (flat outbound settings) vs legacy Xray (settings.vnext).
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, unquote, urlparse

from .diag_log import diag


@dataclass(frozen=True)
class VlessProfile:
    uuid: str
    host: str
    port: int
    security: str
    sni: str
    pbk: str
    sid: str
    spx: str
    fp: str
    alpn: str
    encryption: str
    network: str  # "xhttp" | "raw" | "tcp" | "ws" | "grpc" | "httpupgrade"
    path: str
    host_header: str
    service_name: str
    mode: str
    extra: str
    flow: str
    remark: str


@dataclass(frozen=True)
class VlessCheckResult:
    ok: bool
    external_ip: str = ""
    latency_ms: int = 0
    error: str = ""


_XRAY_FLAT_SCHEMA_CACHE: dict[str, bool] = {}


def is_vless_uri(raw: str) -> bool:
    return raw.strip().lower().startswith("vless://")


def parse_vless_uri(raw: str) -> VlessProfile:
    text = raw.strip()
    if not is_vless_uri(text):
        raise ValueError("Ожидалась ссылка формата vless://...")

    parsed = urlparse(text)
    uuid = unquote(parsed.username or "").strip()
    host = (parsed.hostname or "").strip()
    port = parsed.port or 443
    if not uuid or not host:
        raise ValueError("Некорректная VLESS-ссылка: отсутствует UUID или адрес сервера.")

    qs = parse_qs(parsed.query)

    def _q(key: str, default: str = "") -> str:
        vals = qs.get(key)
        return unquote(vals[0]).strip() if vals else default

    security = _q("security", "reality").lower()
    sni = _q("sni") or _q("serverName")
    pbk = _q("pbk") or _q("publicKey")
    sid = _q("sid") or _q("shortId")
    spx = _q("spx") or _q("spiderX")
    fp = _q("fp") or _q("fingerprint") or "chrome"
    alpn = _q("alpn")
    encryption = _q("encryption", "none") or "none"
    net_type = _q("type", "tcp").lower()
    if net_type == "splithttp":
        net_type = "xhttp"
    path = _q("path", "/")
    host_header = _q("host")
    service_name = _q("serviceName")
    mode = _q("mode", "auto")
    extra = _q("extra")
    flow = _q("flow", "")
    remark = unquote(parsed.fragment or "").strip() or f"{host}:{port}"

    if security == "reality" and (not sni or not pbk):
        raise ValueError("В VLESS Reality ссылке отсутствуют параметры sni или pbk.")

    return VlessProfile(
        uuid=uuid,
        host=host,
        port=int(port),
        security=security,
        sni=sni,
        pbk=pbk,
        sid=sid,
        spx=spx,
        fp=fp,
        alpn=alpn,
        encryption=encryption,
        network=net_type,
        path=path,
        host_header=host_header,
        service_name=service_name,
        mode=mode,
        extra=extra,
        flow=flow,
        remark=remark,
    )


def find_xray_binary() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        base = Path(__file__).resolve().parent.parent.parent.parent
    exe = base / "vendor" / "xray" / "xray.exe"
    if not exe.exists():
        raise FileNotFoundError(f"Не найден встроенный бинарник xray.exe: {exe}")
    return exe


def _uses_flat_vless_outbound(xray_exe: Path) -> bool:
    """Detect whether bundled xray.exe requires Xray v26+ flat VLESS outbound settings."""
    key = str(xray_exe)
    if key in _XRAY_FLAT_SCHEMA_CACHE:
        return _XRAY_FLAT_SCHEMA_CACHE[key]
    flat = True
    try:
        res = subprocess.run(
            [key, "version"],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        m = re.search(r"Xray\s+(\d+)\.(\d+)", res.stdout or "")
        if m:
            major = int(m.group(1))
            # Xray 25.x and 26.x+ migrated VLESS outbound from settings.vnext to flat settings;
            # Xray 1.x / 24.x used settings.vnext.
            flat = major >= 26
    except Exception:
        flat = True
    _XRAY_FLAT_SCHEMA_CACHE[key] = flat
    return flat


def build_xray_client_config(
    profile: VlessProfile,
    listen_port: int,
    *,
    flat_outbound: bool = True,
) -> dict:
    flow_val = profile.flow if (profile.flow and profile.network in ("tcp", "raw")) else ""

    if flat_outbound:
        vless_settings: dict = {
            "address": profile.host,
            "port": profile.port,
            "id": profile.uuid,
            "encryption": profile.encryption or "none",
        }
        if flow_val:
            vless_settings["flow"] = flow_val
    else:
        user_obj: dict = {
            "id": profile.uuid,
            "encryption": profile.encryption or "none",
        }
        if flow_val:
            user_obj["flow"] = flow_val
        vless_settings = {
            "vnext": [
                {
                    "address": profile.host,
                    "port": profile.port,
                    "users": [user_obj],
                }
            ]
        }

    stream: dict = {
        "network": "raw" if profile.network == "tcp" else profile.network,
        "security": profile.security,
    }

    if profile.network == "xhttp":
        xhttp_cfg: dict = {
            "path": profile.path or "/",
            "mode": profile.mode or "auto",
        }
        if profile.host_header:
            xhttp_cfg["host"] = profile.host_header
        if profile.extra:
            try:
                parsed_extra = json.loads(profile.extra)
                if isinstance(parsed_extra, dict):
                    xhttp_cfg["extra"] = parsed_extra
            except Exception:
                pass
        stream["xhttpSettings"] = xhttp_cfg
    elif profile.network == "ws":
        ws_cfg: dict = {"path": profile.path or "/"}
        if profile.host_header:
            ws_cfg["host"] = profile.host_header
        stream["wsSettings"] = ws_cfg
    elif profile.network == "grpc":
        stream["grpcSettings"] = {"serviceName": profile.service_name or ""}
    elif profile.network == "httpupgrade":
        hu_cfg: dict = {"path": profile.path or "/"}
        if profile.host_header:
            hu_cfg["host"] = profile.host_header
        stream["httpupgradeSettings"] = hu_cfg

    if profile.security == "reality":
        stream["realitySettings"] = {
            "fingerprint": profile.fp or "chrome",
            "serverName": profile.sni,
            "publicKey": profile.pbk,
            "shortId": profile.sid,
            "spiderX": profile.spx or "",
        }
    elif profile.security == "tls":
        tls_cfg: dict = {
            "serverName": profile.sni or profile.host,
            "fingerprint": profile.fp or "chrome",
        }
        if profile.alpn:
            tls_cfg["alpn"] = [a.strip() for a in profile.alpn.split(",") if a.strip()]
        stream["tlsSettings"] = tls_cfg

    return {
        "log": {"loglevel": "none"},
        "inbounds": [
            {
                "tag": "local-http",
                "listen": "127.0.0.1",
                "port": listen_port,
                "protocol": "http",
                "settings": {"allowTransparent": False},
            }
        ],
        "outbounds": [
            {
                "tag": "vless-out",
                "protocol": "vless",
                "settings": vless_settings,
                "streamSettings": stream,
            },
        ],
    }


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_local_port(port: int, proc: subprocess.Popen, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.1)
    return False


def _read_xray_failure_output(proc: subprocess.Popen) -> str:
    """Capture combined stdout/stderr from a dead xray process (Xray prints errors to stdout!)."""
    out = ""
    if proc.stdout:
        try:
            out = proc.stdout.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
    if not out:
        return "неизвестная ошибка запуска xray"
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if "failed to" in ln.lower() or "error" in ln.lower():
            return ln[-240:]
    return lines[-1][-240:] if lines else out[-240:]


def check_vless_health(profile: VlessProfile) -> VlessCheckResult:
    """Spin up a temporary xray.exe probe on an ephemeral loopback port and verify egress IP."""
    try:
        xray_exe = find_xray_binary()
    except Exception as exc:
        diag.exception("VLESS", "Бинарник xray.exe не найден", exc)
        return VlessCheckResult(ok=False, error=str(exc))

    probe_port = _pick_free_port()
    flat = _uses_flat_vless_outbound(xray_exe)
    cfg = build_xray_client_config(profile, probe_port, flat_outbound=flat)

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(cfg, tf)
        cfg_path = Path(tf.name)

    proc: Optional[subprocess.Popen] = None
    try:
        proc = subprocess.Popen(
            [str(xray_exe), "run", "-c", str(cfg_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if not _wait_local_port(probe_port, proc, timeout=5.0):
            err_out = _read_xray_failure_output(proc)
            # Automatic fallback if Xray version schema differed from heuristic
            if "vnext" in err_out or "unknown field" in err_out.lower():
                cfg_alt = build_xray_client_config(profile, probe_port, flat_outbound=not flat)
                cfg_path.write_text(json.dumps(cfg_alt), encoding="utf-8")
                _XRAY_FLAT_SCHEMA_CACHE[str(xray_exe)] = not flat
                proc = subprocess.Popen(
                    [str(xray_exe), "run", "-c", str(cfg_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                if not _wait_local_port(probe_port, proc, timeout=5.0):
                    err_out = _read_xray_failure_output(proc)
                else:
                    err_out = ""
            if err_out:
                diag.err("VLESS", "Xray probe не запустился", err_out)
                return VlessCheckResult(ok=False, error=f"Xray не запустился: {err_out}")

        t0 = time.perf_counter()
        proxy_url = f"http://127.0.0.1:{probe_port}"
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
        )
        req = urllib.request.Request(
            "http://api.ipify.org",
            headers={"User-Agent": "ClaudeCompanion/2.0", "Connection": "close"},
        )
        with opener.open(req, timeout=14) as resp:
            ip = resp.read(128).decode("utf-8", errors="replace").strip()
        latency = int((time.perf_counter() - t0) * 1000)
        if not ip:
            diag.warn("VLESS", "Пустой ответ от api.ipify.org через VLESS")
            return VlessCheckResult(ok=False, error="Пустой ответ от api.ipify.org")
        diag.ok(
            "VLESS",
            f"VLESS проверен: IP={ip} ({latency} мс)",
            f"net={profile.network} sec={profile.security} flow={profile.flow or 'none'}",
        )
        return VlessCheckResult(ok=True, external_ip=ip, latency_ms=latency)
    except Exception as exc:
        diag.exception("VLESS", "Ошибка проверки соединения через VLESS", exc)
        return VlessCheckResult(ok=False, error=str(exc))
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except Exception:
                proc.kill()
        cfg_path.unlink(missing_ok=True)


class XrayVlessController:
    """Manages a persistent headless xray.exe client bound to 127.0.0.1:<local_port>."""

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._cfg_path: Optional[Path] = None
        self._local_port: int = 18080
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def start(self, profile: VlessProfile, local_port: int) -> None:
        self.stop()
        xray_exe = find_xray_binary()
        flat = _uses_flat_vless_outbound(xray_exe)
        cfg = build_xray_client_config(profile, local_port, flat_outbound=flat)

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(cfg, tf)
            cfg_path = Path(tf.name)

        proc = subprocess.Popen(
            [str(xray_exe), "run", "-c", str(cfg_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if not _wait_local_port(local_port, proc, timeout=5.0):
            err_out = _read_xray_failure_output(proc)
            proc.terminate()
            cfg_path.unlink(missing_ok=True)
            diag.err("VLESS", f"Не удалось поднять постоянный Xray на 127.0.0.1:{local_port}", err_out)
            raise RuntimeError(f"Не удалось поднять VLESS на 127.0.0.1:{local_port}: {err_out}")

        diag.ok(
            "VLESS",
            f"Xray VLESS запущен на 127.0.0.1:{local_port} (PID={proc.pid})",
            f"network={profile.network} security={profile.security} flat={flat}",
        )
        with self._lock:
            self._proc = proc
            self._cfg_path = cfg_path
            self._local_port = local_port

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            cfg_path = self._cfg_path
            self._proc = None
            self._cfg_path = None

        if proc is not None and proc.poll() is None:
            diag.info("VLESS", f"Останавливаю Xray VLESS (PID={proc.pid})")
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except Exception:
                proc.kill()

        if cfg_path is not None:
            cfg_path.unlink(missing_ok=True)
