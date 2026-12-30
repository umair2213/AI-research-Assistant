"""
tools/safe_http.py
──────────────────
Bounded HTTP fetching shared by every network tool.

One call has:
  • a total deadline (DNS, connect, TLS, headers, body and redirects together),
  • a cap on the bytes kept, applied after decompression,
  • a scheme allow-list, checked on every redirect hop,
  • with public_only=True (URLs chosen by the model or a user): the host is resolved
    here, every address must be public, and the socket is opened to one of exactly
    those addresses, so a second DNS answer cannot redirect the connection.

Depends only on urllib3 and certifi (both installed with requests), so the
standalone MCP server can import it.
"""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import threading
import time
import urllib.request
import zlib
from contextvars import ContextVar
from dataclasses import dataclass
from urllib.parse import urlencode, urljoin

import certifi
import urllib3
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool

MAX_BYTES = 2 * 1024 * 1024
_REDIRECTS = {301, 302, 303, 307, 308}
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
# Only 2000::/3 is allocated for global unicast; this leaves out site-local, SRv6, etc.
_GLOBAL_V6 = ipaddress.ip_network("2000::/3")
# Reserved ranges that some Python versions still report as global.
_RESERVED = (ipaddress.ip_network("192.88.99.0/24"), ipaddress.ip_network("3fff::/20"))


class FetchError(Exception):
    """A fetch that was refused or failed. The message is short and holds no URL or secret."""


@dataclass
class Response:
    status: int
    content_type: str
    content: bytes
    truncated: bool

    @property
    def charset(self) -> str | None:
        for part in self.content_type.split(";")[1:]:
            name, _, value = part.strip().partition("=")
            if name.lower() == "charset" and value:
                return value.strip("\"' ")
        return None

    def json(self):
        if self.truncated:
            raise FetchError("response too large")
        try:
            return json.loads(self.content)
        except ValueError:
            raise FetchError("invalid response from the server") from None


def web_timeout() -> float:
    """WEB_TIMEOUT, shortened to what is left of the current run's time budget."""
    from config import settings
    from config.runtime import remaining

    limit = getattr(settings, "WEB_TIMEOUT", 20)
    left = remaining()
    return limit if left is None else max(min(limit, left), 0.1)


def is_public_address(address: str) -> bool:
    """True only for globally routable unicast addresses, including embedded IPv4 ones."""
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6:
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip.sixtofour:
            ip = ip.sixtofour
        elif ip in _NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        elif ip not in _GLOBAL_V6:
            return False
    if any(ip in network for network in _RESERVED):
        return False
    return ip.is_global and not ip.is_multicast


class _Call:
    """Deadline and open sockets of one fetch."""

    def __init__(self, timeout: float, public_only: bool) -> None:
        self.expires = time.monotonic() + timeout
        self.public_only = public_only
        self.expired = False
        self._sockets: list[socket.socket] = []
        self._lock = threading.Lock()

    def remaining(self) -> float:
        left = self.expires - time.monotonic()
        if self.expired or left <= 0:
            raise FetchError("timed out")
        return left

    def track(self, sock: socket.socket) -> None:
        # A duplicate, because TLS wrapping detaches the original object.
        with self._lock:
            self._sockets.append(sock.dup())
            if self.expired:
                self._shutdown()

    def abort(self) -> None:
        """Timer callback: unblock whatever read is in progress."""
        with self._lock:
            self.expired = True
            self._shutdown()

    def close(self) -> None:
        with self._lock:
            for sock in self._sockets:
                sock.close()
            self._sockets.clear()

    def _shutdown(self) -> None:
        for sock in self._sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # already closed by the peer


_call: ContextVar[_Call] = ContextVar("safe_http_call")


def _resolve(host: str, port: int, timeout: float) -> list[str]:
    """getaddrinfo has no timeout of its own, so wait for it on a helper thread."""
    box: list = []

    def work() -> None:
        try:
            box.append(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except (OSError, UnicodeError) as exc:
            box.append(exc)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(timeout)
    if not box:
        raise FetchError("timed out")
    if isinstance(box[0], Exception):
        raise FetchError("could not resolve the host name")
    return list(dict.fromkeys(info[4][0] for info in box[0]))


def _open_socket(host: str, port: int) -> socket.socket:
    call = _call.get()
    addresses = _resolve(host, port, call.remaining())
    if call.public_only and not all(is_public_address(a) for a in addresses):
        raise FetchError("address not allowed (not a public internet address)")
    for address in addresses:
        try:
            sock = socket.create_connection((address, port), timeout=call.remaining())
        except OSError:
            continue
        call.track(sock)
        return sock
    raise FetchError("connection failed")


class _Connection(HTTPConnection):
    def _new_conn(self) -> socket.socket:
        return _open_socket(self._dns_host, self.port)


class _TLSConnection(HTTPSConnection):
    def _new_conn(self) -> socket.socket:
        return _open_socket(self._dns_host, self.port)


class _Pool(HTTPConnectionPool):
    ConnectionCls = _Connection


class _TLSPool(HTTPSConnectionPool):
    ConnectionCls = _TLSConnection


def _manager(scheme: str, host: str, public_only: bool) -> urllib3.PoolManager:
    ca = os.getenv("REQUESTS_CA_BUNDLE") or os.getenv("SSL_CERT_FILE") or certifi.where()
    # A proxy would do its own resolving, which defeats the address check, so it is
    # only used for the fixed API hosts.
    if not public_only:
        proxy = urllib.request.getproxies().get(scheme)
        if proxy and not urllib.request.proxy_bypass(host):
            return urllib3.ProxyManager(proxy, ca_certs=ca)
    manager = urllib3.PoolManager(ca_certs=ca)
    manager.pool_classes_by_scheme = {"http": _Pool, "https": _TLSPool}
    return manager


def _read(raw, call: _Call, max_bytes: int) -> tuple[bytes, bool]:
    """Read at most max_bytes of decoded body. Decompression is bounded as well."""
    encoding = raw.headers.get("content-encoding", "").strip().lower()
    if encoding in ("", "identity"):
        decoder = None
    elif encoding in ("gzip", "x-gzip", "deflate"):
        decoder = zlib.decompressobj(zlib.MAX_WBITS | 32)  # gzip or zlib header
    else:
        raise FetchError("unsupported content encoding")

    body = bytearray()
    received = 0
    while len(body) <= max_bytes and received <= max_bytes:
        call.remaining()
        chunk = raw.read1(65536, decode_content=False)
        if not chunk:
            break
        received += len(chunk)
        body += decoder.decompress(chunk, max_bytes + 1 - len(body)) if decoder else chunk
    call.remaining()  # an aborted socket reads as a normal end of stream
    truncated = len(body) > max_bytes or received > max_bytes
    return bytes(body[:max_bytes]), truncated


def fetch(url: str, *, timeout: float, method: str = "GET", params: dict | None = None,
          headers: dict | None = None, json_body: dict | None = None,
          public_only: bool = True, max_redirects: int = 0, max_bytes: int = MAX_BYTES,
          allow_type=None) -> Response:
    """Fetch a URL within `timeout` seconds in total. Raises FetchError only.

    public_only=False is for fixed, trusted API hosts; those must use HTTPS.
    allow_type, if given, is called with the media type before the body is read.
    """
    if params:
        url = f"{url}?{urlencode(params)}"
    headers = {"Accept-Encoding": "gzip, deflate", **(headers or {})}
    body = None
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    schemes = ("http", "https") if public_only else ("https",)

    call = _Call(timeout, public_only)
    token = _call.set(call)
    timer = threading.Timer(timeout, call.abort)
    timer.daemon = True
    timer.start()
    try:
        for _ in range(max_redirects + 1):
            parsed = urllib3.util.parse_url(url)
            if (parsed.scheme or "").lower() not in schemes or not parsed.host:
                raise FetchError("only http and https web addresses are allowed")
            if parsed.auth:
                raise FetchError("web addresses containing a user name are not allowed")
            manager = _manager(parsed.scheme.lower(), parsed.host, public_only)
            try:
                raw = manager.request(
                    method, url, headers=headers, body=body, redirect=False, retries=False,
                    preload_content=False, timeout=urllib3.Timeout(total=call.remaining()),
                )
                location = raw.headers.get("location")
                if raw.status in _REDIRECTS and location and max_redirects:
                    url = urljoin(url, location)  # the redirect body is never read
                    continue
                if not 200 <= raw.status < 300:
                    raise FetchError(f"HTTP {raw.status}")
                content_type = raw.headers.get("content-type", "")
                if allow_type and not allow_type(content_type.split(";")[0].strip().lower()):
                    raise FetchError("unsupported content type (only text pages can be read)")
                content, truncated = _read(raw, call, max_bytes)
                return Response(raw.status, content_type, content, truncated)
            finally:
                manager.clear()
        raise FetchError("too many redirects")
    except FetchError:
        if call.expired:
            raise FetchError("timed out") from None
        raise
    except Exception as exc:
        if call.expired or isinstance(exc, (urllib3.exceptions.TimeoutError, socket.timeout)):
            raise FetchError("timed out") from None
        if isinstance(exc, urllib3.exceptions.SSLError):
            raise FetchError("TLS certificate or handshake error") from None
        raise FetchError("request failed") from None
    finally:
        timer.cancel()
        call.close()
        _call.reset(token)
