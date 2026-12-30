"""Local loopback-only HTTP/HTTPS proxy forwarder with strict upstream routing
and instant tunnel termination on stop."""

from __future__ import annotations

import asyncio
import base64
import struct
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlsplit

from .config import UpstreamProxy
from .diag_log import diag

CONNECT_TIMEOUT = 18.0
HANDSHAKE_TIMEOUT = 15.0
READ_CHUNK = 65536


@dataclass(frozen=True)
class ProxyCheckResult:
    ok: bool
    scheme: str
    external_ip: str = ""
    latency_ms: int = 0
    error: str = ""


async def _open_upstream_socks5(
    proxy: UpstreamProxy,
    target_host: str,
    target_port: int,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(proxy.host, proxy.port),
        timeout=CONNECT_TIMEOUT,
    )
    try:
        writer.write(b"\x05\x02\x00\x02" if proxy.has_auth else b"\x05\x01\x00")
        await writer.drain()

        resp = await asyncio.wait_for(reader.readexactly(2), timeout=HANDSHAKE_TIMEOUT)
        if resp[0] != 0x05:
            raise ConnectionError("Не SOCKS5 прокси")
        method = resp[1]
        if method == 0xFF:
            raise PermissionError("SOCKS5 отклонил авторизацию")

        if method == 0x02:
            user_b = proxy.username.encode("utf-8")
            pass_b = proxy.password.encode("utf-8")
            writer.write(bytes([0x01, len(user_b)]) + user_b + bytes([len(pass_b)]) + pass_b)
            await writer.drain()
            auth_resp = await asyncio.wait_for(reader.readexactly(2), timeout=HANDSHAKE_TIMEOUT)
            if auth_resp[1] != 0x00:
                raise PermissionError("Неверный логин/пароль SOCKS5")
        elif method != 0x00:
            raise ConnectionError(f"Неподдерживаемый метод SOCKS5: {method}")

        host_b = target_host.encode("idna")
        req = b"\x05\x01\x00\x03" + bytes([len(host_b)]) + host_b + struct.pack("!H", target_port)
        writer.write(req)
        await writer.drain()

        hdr = await asyncio.wait_for(reader.readexactly(4), timeout=HANDSHAKE_TIMEOUT)
        if hdr[0] != 0x05 or hdr[1] != 0x00:
            raise ConnectionError(f"SOCKS5 CONNECT отклонён (код {hdr[1]})")

        atyp = hdr[3]
        if atyp == 0x01:
            await asyncio.wait_for(reader.readexactly(6), timeout=HANDSHAKE_TIMEOUT)
        elif atyp == 0x03:
            alen = (await asyncio.wait_for(reader.readexactly(1), timeout=HANDSHAKE_TIMEOUT))[0]
            await asyncio.wait_for(reader.readexactly(alen + 2), timeout=HANDSHAKE_TIMEOUT)
        elif atyp == 0x04:
            await asyncio.wait_for(reader.readexactly(18), timeout=HANDSHAKE_TIMEOUT)
        else:
            raise ConnectionError(f"Неизвестный ATYP: {atyp}")

        return reader, writer
    except Exception:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise


async def _open_upstream_http(
    proxy: UpstreamProxy,
    target_host: str,
    target_port: int,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(proxy.host, proxy.port),
        timeout=CONNECT_TIMEOUT,
    )
    try:
        headers = [
            f"CONNECT {target_host}:{target_port} HTTP/1.1",
            f"Host: {target_host}:{target_port}",
            "Proxy-Connection: Keep-Alive",
        ]
        if proxy.has_auth:
            token = base64.b64encode(f"{proxy.username}:{proxy.password}".encode("utf-8")).decode("ascii")
            headers.append(f"Proxy-Authorization: Basic {token}")
        writer.write(("\r\n".join(headers) + "\r\n\r\n").encode("ascii"))
        await writer.drain()

        status_line = await asyncio.wait_for(reader.readline(), timeout=HANDSHAKE_TIMEOUT)
        if not status_line:
            raise ConnectionError("HTTP прокси закрыл соединение")
        status_text = status_line.decode("latin-1", errors="replace").strip()
        parts = status_text.split(" ", 2)
        if len(parts) < 2 or not parts[1].isdigit():
            raise ConnectionError(f"Некорректный ответ прокси: {status_text}")
        code = int(parts[1])

        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=HANDSHAKE_TIMEOUT)
            if not line or line in (b"\r\n", b"\n"):
                break

        if code == 407:
            raise PermissionError("Неверный логин/пароль HTTP прокси (407)")
        if code != 200:
            raise ConnectionError(f"HTTP CONNECT ошибка: {status_text}")

        return reader, writer
    except Exception:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise


async def open_upstream_tunnel(
    proxy: UpstreamProxy,
    resolved_scheme: str,
    target_host: str,
    target_port: int,
    retries: int = 2,
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            if resolved_scheme == "socks5":
                return await _open_upstream_socks5(proxy, target_host, target_port)
            if resolved_scheme == "http":
                return await _open_upstream_http(proxy, target_host, target_port)
            raise ValueError(f"Неподдерживаемый протокол: {resolved_scheme}")
        except PermissionError:
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.45 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


async def _probe_single_scheme(proxy: UpstreamProxy, scheme: str) -> ProxyCheckResult:
    t0 = time.perf_counter()
    writer = None
    try:
        reader, writer = await open_upstream_tunnel(proxy, scheme, "api.ipify.org", 80)
        writer.write(
            b"GET / HTTP/1.1\r\n"
            b"Host: api.ipify.org\r\n"
            b"User-Agent: ClaudeCompanion/2.0\r\n"
            b"Connection: close\r\n\r\n"
        )
        await writer.drain()

        raw = await asyncio.wait_for(reader.read(4096), timeout=HANDSHAKE_TIMEOUT)
        text = raw.decode("latin-1", errors="replace")
        _, _, body = text.partition("\r\n\r\n")
        ip = body.strip().splitlines()[-1].strip() if body.strip() else ""
        latency = int((time.perf_counter() - t0) * 1000)
        if not ip:
            return ProxyCheckResult(ok=False, scheme=scheme, error="Пустой ответ от api.ipify.org")
        return ProxyCheckResult(ok=True, scheme=scheme, external_ip=ip, latency_ms=latency)
    except Exception as exc:
        return ProxyCheckResult(ok=False, scheme=scheme, error=str(exc))
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def check_proxy_health_async(proxy: UpstreamProxy) -> ProxyCheckResult:
    if proxy.scheme in ("http", "socks5"):
        return await _probe_single_scheme(proxy, proxy.scheme)

    res_http = await _probe_single_scheme(proxy, "http")
    if res_http.ok:
        return res_http
    res_socks = await _probe_single_scheme(proxy, "socks5")
    if res_socks.ok:
        return res_socks

    diag.warn("PROXY", f"Проверка прокси не прошла", f"HTTP: {res_http.error} | SOCKS5: {res_socks.error}")
    return ProxyCheckResult(
        ok=False,
        scheme="auto",
        error=f"HTTP: {res_http.error} | SOCKS5: {res_socks.error}",
    )


def check_proxy_health(proxy: UpstreamProxy) -> ProxyCheckResult:
    return asyncio.run(check_proxy_health_async(proxy))


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            data = await reader.read(READ_CHUNK)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError, OSError):
        pass
    finally:
        try:
            if writer.can_write_eof():
                writer.write_eof()
        except Exception:
            pass


class LocalProxyController:
    def __init__(self, on_log: Optional[Callable[[str], None]] = None) -> None:
        self._on_log = on_log
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Optional[asyncio.AbstractServer] = None
        self._stop_event: Optional[asyncio.Event] = None
        self._running = False
        self._active_conns = 0
        self._lock = threading.Lock()
        self._active_writers: set[asyncio.StreamWriter] = set()
        self._active_tasks: set[asyncio.Task[None]] = set()
        self._upstream: Optional[UpstreamProxy] = None
        self._resolved_scheme: str = "http"
        self._local_port: int = 18080

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def active_connections(self) -> int:
        with self._lock:
            return self._active_conns

    @property
    def local_port(self) -> int:
        return self._local_port

    def start(self, upstream: UpstreamProxy, resolved_scheme: str, local_port: int) -> None:
        if self._running:
            self.stop()

        self._upstream = upstream
        self._resolved_scheme = resolved_scheme
        self._local_port = local_port

        ready = threading.Event()
        start_error: list[Exception] = []

        def _runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            self._stop_event = asyncio.Event()

            async def _serve() -> None:
                try:
                    self._server = await asyncio.start_server(
                        self._handle_client,
                        host="127.0.0.1",
                        port=local_port,
                    )
                except Exception as exc:
                    start_error.append(exc)
                    ready.set()
                    return

                self._running = True
                ready.set()
                assert self._stop_event is not None
                await self._stop_event.wait()

                self._server.close()
                for w in list(self._active_writers):
                    try:
                        w.close()
                    except Exception:
                        pass
                for t in list(self._active_tasks):
                    t.cancel()
                if self._active_tasks:
                    await asyncio.gather(*list(self._active_tasks), return_exceptions=True)
                await self._server.wait_closed()
                self._running = False

            try:
                loop.run_until_complete(_serve())
            finally:
                pending = asyncio.all_tasks(loop)
                for t in pending:
                    t.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.close()
                self._loop = None
                self._running = False

        self._thread = threading.Thread(target=_runner, name="LocalProxyThread", daemon=True)
        self._thread.start()
        ready.wait(timeout=5.0)
        if start_error:
            raise start_error[0]

    def stop(self) -> None:
        if self._loop and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._running = False

    async def _handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        current_task = asyncio.current_task()
        if current_task is not None:
            self._active_tasks.add(current_task)
        self._active_writers.add(client_writer)
        with self._lock:
            self._active_conns += 1

        up_writer: Optional[asyncio.StreamWriter] = None
        try:
            request_line = await asyncio.wait_for(client_reader.readline(), timeout=HANDSHAKE_TIMEOUT)
            if not request_line:
                return

            line_str = request_line.decode("latin-1", errors="replace").strip()
            parts = line_str.split(" ")
            if len(parts) < 3:
                return
            method, target, version = parts[0].upper(), parts[1], parts[2]

            raw_headers: list[bytes] = []
            while True:
                hline = await asyncio.wait_for(client_reader.readline(), timeout=HANDSHAKE_TIMEOUT)
                if not hline or hline in (b"\r\n", b"\n"):
                    break
                raw_headers.append(hline)

            assert self._upstream is not None

            if method == "CONNECT":
                host, port = self._parse_host_port(target, default_port=443)
                try:
                    up_reader, up_writer = await open_upstream_tunnel(
                        self._upstream, self._resolved_scheme, host, port
                    )
                    self._active_writers.add(up_writer)
                except Exception:
                    client_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
                    await client_writer.drain()
                    return

                client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await client_writer.drain()
                await self._relay(client_reader, client_writer, up_reader, up_writer)
            else:
                parsed = urlsplit(target)
                host = parsed.hostname or ""
                port = parsed.port or 80
                if not host:
                    client_writer.write(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n")
                    await client_writer.drain()
                    return

                path = parsed.path or "/"
                if parsed.query:
                    path = f"{path}?{parsed.query}"

                try:
                    up_reader, up_writer = await open_upstream_tunnel(
                        self._upstream, self._resolved_scheme, host, port
                    )
                    self._active_writers.add(up_writer)
                except Exception:
                    client_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\n")
                    await client_writer.drain()
                    return

                out = bytearray(f"{method} {path} {version}\r\n".encode("latin-1"))
                for h in raw_headers:
                    if h.lower().startswith(b"proxy-"):
                        continue
                    out.extend(h)
                out.extend(b"\r\n")
                up_writer.write(out)
                await up_writer.drain()
                await self._relay(client_reader, client_writer, up_reader, up_writer)

        except (asyncio.TimeoutError, asyncio.CancelledError, ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            if up_writer is not None:
                self._active_writers.discard(up_writer)
                up_writer.close()
                try:
                    await up_writer.wait_closed()
                except Exception:
                    pass
            self._active_writers.discard(client_writer)
            client_writer.close()
            try:
                await client_writer.wait_closed()
            except Exception:
                pass
            if current_task is not None:
                self._active_tasks.discard(current_task)
            with self._lock:
                self._active_conns -= 1

    @staticmethod
    def _parse_host_port(target: str, default_port: int) -> tuple[str, int]:
        if target.startswith("["):
            end = target.find("]")
            host = target[1:end]
            rest = target[end + 1 :]
            port = int(rest[1:]) if rest.startswith(":") else default_port
            return host, port
        if ":" in target:
            host, port_s = target.rsplit(":", 1)
            return host, int(port_s)
        return target, default_port

    @staticmethod
    async def _relay(
        c_reader: asyncio.StreamReader,
        c_writer: asyncio.StreamWriter,
        u_reader: asyncio.StreamReader,
        u_writer: asyncio.StreamWriter,
    ) -> None:
        t1 = asyncio.create_task(_pipe(c_reader, u_writer))
        t2 = asyncio.create_task(_pipe(u_reader, c_writer))
        _, pending = await asyncio.wait([t1, t2], return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
