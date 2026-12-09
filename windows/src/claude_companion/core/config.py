"""Configuration loading, saving, proxy string parsing, and display masking."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from .. import DEFAULT_LOCAL_PORT, DEFAULT_PACKAGE_FAMILY


@dataclass(frozen=True)
class UpstreamProxy:
    """Normalized upstream proxy endpoint."""

    scheme: str  # "auto" | "http" | "socks5"
    host: str
    port: int
    username: str = ""
    password: str = ""

    @property
    def has_auth(self) -> bool:
        return bool(self.username or self.password)

    def masked_display(self) -> str:
        auth = f"{self.username}:***@" if self.has_auth else ""
        return f"{self.scheme}://{auth}{self.host}:{self.port}"


@dataclass
class AppConfig:
    """Persisted user settings stored outside the repository in %APPDATA%."""

    proxy_raw: str = ""
    verified_proxy_raw: str = ""
    proxy_locked: bool = False
    clean_choice_done_for_proxy: str = ""
    scheme: str = "auto"  # "auto" | "http" | "socks5"
    local_port: int = DEFAULT_LOCAL_PORT
    package_family_name: str = DEFAULT_PACKAGE_FAMILY


def mask_proxy_for_lock(raw: str) -> str:
    """Return a darkened/masked representation hiding credentials while locked."""
    text = raw.strip()
    if not text:
        return ""
    if text.lower().startswith("vless://"):
        try:
            parsed = urlparse(text)
            host = parsed.hostname or "vless"
            port = parsed.port or 443
            return f"vless://{host}:{port}  • • • • • •"
        except Exception:
            return "vless://  • • • • • • • •"
    try:
        p = parse_proxy_string(text, default_scheme="auto")
        if p.has_auth:
            return f"{p.host}:{p.port}  • • • • • • • •"
        return f"{p.host}:{p.port}"
    except Exception:
        return "• • • • • • • • • • • •"


def get_config_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home())
    return Path(appdata) / "ClaudeProxyGuard" / "config.json"


def load_config() -> AppConfig:
    path = get_config_path()
    if not path.exists():
        return AppConfig()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        verified = str(data.get("verified_proxy_raw", ""))
        raw = str(data.get("proxy_raw", ""))
        # Migrate gracefully if proxy_locked wasn't stored yet
        locked_default = bool(verified and raw and verified == raw)
        return AppConfig(
            proxy_raw=raw,
            verified_proxy_raw=verified,
            proxy_locked=bool(data.get("proxy_locked", locked_default)),
            clean_choice_done_for_proxy=str(data.get("clean_choice_done_for_proxy", "")),
            scheme=str(data.get("scheme", "auto")).lower(),
            local_port=int(data.get("local_port", DEFAULT_LOCAL_PORT)),
            package_family_name=str(data.get("package_family_name", DEFAULT_PACKAGE_FAMILY)),
        )
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> Path:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def parse_proxy_string(raw: str, default_scheme: str = "auto") -> UpstreamProxy:
    """Parse proxy strings in common formats."""
    text = raw.strip()
    if not text:
        raise ValueError("Введите адрес прокси.")

    scheme = default_scheme.lower().strip()
    if scheme not in ("auto", "http", "socks5"):
        scheme = "auto"

    if "://" in text:
        parsed = urlparse(text)
        url_scheme = parsed.scheme.lower()
        if url_scheme in ("socks5", "socks5h", "socks"):
            scheme = "socks5"
        elif url_scheme in ("http", "https"):
            scheme = "http"
        else:
            raise ValueError(f"Неподдерживаемая схема: {url_scheme}")

        if not parsed.hostname or not parsed.port:
            raise ValueError("Не удалось разобрать host и port.")

        return UpstreamProxy(
            scheme=scheme,
            host=parsed.hostname,
            port=int(parsed.port),
            username=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
        )

    if "@" in text:
        creds, hostport = text.rsplit("@", 1)
        if ":" not in hostport:
            raise ValueError("Ожидался формат user:pass@host:port.")
        host, port_s = hostport.rsplit(":", 1)
        user, _, pwd = creds.partition(":")
        return UpstreamProxy(
            scheme=scheme,
            host=host.strip(),
            port=_parse_port(port_s),
            username=user,
            password=pwd,
        )

    parts = text.split(":")
    if len(parts) == 2:
        host, port_s = parts
        return UpstreamProxy(scheme=scheme, host=host.strip(), port=_parse_port(port_s))
    if len(parts) >= 4:
        host = parts[0].strip()
        port = _parse_port(parts[1])
        user = parts[2]
        pwd = ":".join(parts[3:])
        return UpstreamProxy(scheme=scheme, host=host, port=port, username=user, password=pwd)

    raise ValueError("Формат: host:port:user:pass, host:port или socks5://user:pass@host:port")


def _parse_port(port_s: str) -> int:
    try:
        port = int(port_s.strip())
    except ValueError as exc:
        raise ValueError(f"Некорректный порт: {port_s}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"Порт вне диапазона 1..65535: {port}")
    return port
