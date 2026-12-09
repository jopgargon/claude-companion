"""Native Xray-core VLESS (XHTTP / TCP Vision + Reality) client controller for macOS.

Parses vless:// URIs and runs the bundled macOS xray binary headlessly
bound strictly to 127.0.0.1:<local_port> as an HTTP/HTTPS proxy.
"""

from __future__ import annotations

import json
import os
import socket
import stat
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


@dataclass(frozen=True)
class VlessProfile:
    uuid: str
    host: str
    port: int
    security: str
    sni: str
    pbk: str
    sid: str
    fp: str
    network: str  # "xhttp" | "raw" | "tcp" | "ws" | "grpc"
    path: str
    mode: str
    flow: str
    remark: str


@dataclass(frozen=True)
class VlessCheckResult:
    ok: bool
    external_ip: str = ""
    latency_ms: int = 0
    error: str = ""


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
    pbk = _q("pbk")
    sid = _q("sid")
    fp = _q("fp", "chrome")
    net_type = _q("type", "tcp").lower()
    path = _q("path", "/")
    mode = _q("mode", "auto")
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
        fp=fp,
        network=net_type,
        path=path,
        mode=mode,
        flow=flow,
        remark=remark,
    )


def find_xray_binary() -> Path:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "vendor" / "xray" / "xray")
        # PyInstaller macOS .app Contents/Frameworks or Contents/Resources
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "vendor" / "xray" / "xray")
        candidates.append(exe_dir.parent / "Resources" / "vendor" / "xray" / "xray")
        candidates.append(exe_dir.parent / "Frameworks" / "vendor" / "xray" / "xray")
    else:
        base = Path(__file__).resolve().parent.parent.parent.parent
        candidates.append(base / "vendor" / "xray" / "xray")

    for bin_path in candidates:
        if bin_path.exists():
            try:
                cur_mode = bin_path.stat().st_mode
                if not (cur_mode & stat.S_IXUSR):
                    os.chmod(bin_path, cur_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except OSError:
                pass
            return bin_path

    raise FileNotFoundError("Не найден встроенный бинарник xray для macOS (vendor/xray/xray).")


def build_xray_client_config(profile: VlessProfile, listen_port: int) -> dict:
    user_obj: dict = {
        "id": profile.uuid,
        "encryption": "none",
    }
    if profile.flow and profile.network in ("tcp", "raw"):
        user_obj["flow"] = profile.flow

    stream: dict = {
        "network": "raw" if profile.network == "tcp" else profile.network,
        "security": profile.security,
    }

    if profile.network == "xhttp":
        stream["xhttpSettings"] = {
            "path": profile.path or "/",
            "mode": profile.mode or "auto",
        }
    elif profile.network == "ws":
        stream["wsSettings"] = {"path": profile.path or "/"}

    if profile.security == "reality":
        stream["realitySettings"] = {
            "show": False,
            "fingerprint": profile.fp or "chrome",
            "serverName": profile.sni,
            "publicKey": profile.pbk,
            "shortId": profile.sid,
            "spiderX": "",
        }
    elif profile.security == "tls":
        stream["tlsSettings"] = {
            "serverName": profile.sni or profile.host,
            "fingerprint": profile.fp or "chrome",
        }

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
                "settings": {
                    "vnext": [
                        {
                            "address": profile.host,
                            "port": profile.port,
                            "users": [user_obj],
                        }
                    ]
                },
                "streamSettings": stream,
            },
            {"tag": "block", "protocol": "blackhole"},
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


def check_vless_health(profile: VlessProfile) -> VlessCheckResult:
    """Spin up a temporary xray probe on an ephemeral loopback port and verify egress IP."""
    try:
        xray_bin = find_xray_binary()
    except Exception as exc:
        return VlessCheckResult(ok=False, error=str(exc))

    probe_port = _pick_free_port()
    cfg = build_xray_client_config(profile, probe_port)

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(cfg, tf)
        cfg_path = Path(tf.name)

    proc: Optional[subprocess.Popen] = None
    try:
        proc = subprocess.Popen(
            [str(xray_bin), "run", "-c", str(cfg_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        if not _wait_local_port(probe_port, proc, timeout=5.0):
            err_out = ""
            if proc.stderr:
                try:
                    err_out = proc.stderr.read().decode("utf-8", errors="replace").strip()[-180:]
                except Exception:
                    pass
            return VlessCheckResult(ok=False, error=f"Xray не запустился: {err_out or 'ошибка конфига'}")

        t0 = time.perf_counter()
        proxy_url = f"http://127.0.0.1:{probe_port}"
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
        )
        req = urllib.request.Request(
            "http://api.ipify.org",
            headers={"User-Agent": "ClaudeCompanionMac/2.0", "Connection": "close"},
        )
        with opener.open(req, timeout=12) as resp:
            ip = resp.read(128).decode("utf-8", errors="replace").strip()
        latency = int((time.perf_counter() - t0) * 1000)
        if not ip:
            return VlessCheckResult(ok=False, error="Пустой ответ от api.ipify.org")
        return VlessCheckResult(ok=True, external_ip=ip, latency_ms=latency)
    except Exception as exc:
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
    """Manages a persistent headless xray client bound to 127.0.0.1:<local_port>."""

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
        xray_bin = find_xray_binary()
        cfg = build_xray_client_config(profile, local_port)

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(cfg, tf)
            cfg_path = Path(tf.name)

        proc = subprocess.Popen(
            [str(xray_bin), "run", "-c", str(cfg_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        if not _wait_local_port(local_port, proc, timeout=5.0):
            proc.terminate()
            cfg_path.unlink(missing_ok=True)
            raise RuntimeError(f"Не удалось поднять VLESS на 127.0.0.1:{local_port}")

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
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except Exception:
                proc.kill()

        if cfg_path is not None:
            cfg_path.unlink(missing_ok=True)
