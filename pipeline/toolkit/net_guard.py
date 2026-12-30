"""Public HTTP(S) only for posting-derived URLs, with DNS pinning and checked redirects (Centoist #12)."""
import ipaddress
import socket
import urllib.parse
from urllib import request
from urllib.error import URLError

MAX_REDIRECTS = 10
MAX_BYTES = 64 * 1024 * 1024
_READ_CHUNK = 64 * 1024
_CROSS_ORIGIN_STRIP = frozenset(("authorization", "cookie", "proxy-authorization"))


def _public(ip):
    """True only for globally routable unicast IPv4/IPv6 addresses."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None:
            return _public(str(addr.ipv4_mapped))
        if addr.sixtofour is not None and not _public(str(addr.sixtofour)):
            return False
        if addr.teredo is not None and not all(_public(str(part)) for part in addr.teredo):
            return False
    return (
        addr.is_global
        and not addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_multicast
        and not addr.is_reserved
        and not addr.is_unspecified
        and not getattr(addr, "is_site_local", False)
    )


def _parse_legacy_ipv4(host):
    """Parse BSD inet_aton / WHATWG IPv4 forms (decimal, octal, hex, 1-4 parts), else None."""
    raw = host.rstrip(".")
    if not raw:
        return None
    parts = raw.split(".")
    if len(parts) > 4 or any(not p for p in parts):
        return None
    nums = []
    for p in parts:
        if p.startswith(("0x", "0X")):
            if len(p) <= 2 or not all(c in "0123456789abcdefABCDEF" for c in p[2:]):
                return None
            nums.append(int(p[2:], 16))
        elif p.startswith("0") and len(p) > 1:
            if not all(c in "01234567" for c in p):
                return None
            nums.append(int(p, 8))
        elif p.isascii() and p.isdigit():
            nums.append(int(p, 10))
        else:
            return None
    if len(nums) == 1:
        if not (0 <= nums[0] <= 0xFFFFFFFF):
            return None
        val = nums[0]
    elif len(nums) == 2:
        if not (0 <= nums[0] <= 0xFF and 0 <= nums[1] <= 0xFFFFFF):
            return None
        val = (nums[0] << 24) | nums[1]
    elif len(nums) == 3:
        if not (0 <= nums[0] <= 0xFF and 0 <= nums[1] <= 0xFF and 0 <= nums[2] <= 0xFFFF):
            return None
        val = (nums[0] << 24) | (nums[1] << 16) | nums[2]
    else:
        if any(not (0 <= n <= 0xFF) for n in nums):
            return None
        val = (nums[0] << 24) | (nums[1] << 16) | (nums[2] << 8) | nums[3]
    return ipaddress.IPv4Address(val)


def _check_host(host):
    if not host or any(ord(c) <= 0x20 or ord(c) == 0x7F or c in "@\\%" for c in host):
        raise URLError("refused posting host")
    if ":" in host:
        if not _public(host):
            raise URLError("non-public posting address")
        return
    try:
        ascii_host = host.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError:
        raise URLError("refused posting host") from None
    if not ascii_host or ascii_host == "localhost" or ascii_host.endswith(".localhost"):
        raise URLError("refused posting host")
    legacy = _parse_legacy_ipv4(ascii_host)
    if legacy is not None and not _public(str(legacy)):
        raise URLError("non-public posting address")


def validate_url(url):
    """Validate scheme, absence of userinfo/control chars, port and literal/localhost host."""
    if not isinstance(url, str) or not url or any(ord(c) < 0x20 or ord(c) == 0x7F for c in url):
        raise URLError("refused posting url")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise URLError("refused posting scheme")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc or "\\" in parsed.netloc:
        raise URLError("refused posting userinfo")
    try:
        _ = parsed.port
    except ValueError:
        raise URLError("refused posting port") from None
    _check_host(parsed.hostname)
    return parsed


def _check_no_proxy(req):
    if req.has_proxy() or getattr(req, "_tunnel_host", None):
        raise URLError("proxy not allowed")


def _connect(address, timeout, source_address):
    """Resolve once, verify every DNS answer is public, and connect directly to that numeric address."""
    host, port = address
    _check_host(host)
    targets = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not targets or not all(_public(sa[0]) for *_, sa in targets):
        raise URLError("non-public posting address")
    last = None
    for family, kind, proto, _, sa in targets:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as exc:
            sock.close()
            last = exc
    raise last


class _ValidateHandler(request.BaseHandler):
    handler_order = 100

    def http_request(self, req):
        _check_no_proxy(req)
        validate_url(req.full_url)
        return req

    https_request = http_request


class _PublicHTTP(request.HTTPSHandler, request.HTTPHandler):
    def do_open(self, http_class, req, **kwargs):
        def connection(*args, **kw):
            conn = http_class(*args, **kw)
            # Keep the hostname for the Host header, TLS SNI and certificate verification.
            conn._create_connection = _connect
            return conn

        try:
            return super().do_open(connection, req, **kwargs)
        except URLError as exc:
            # AbstractHTTPHandler.do_open wraps OSError (which includes URLError) in another URLError.
            if isinstance(exc.reason, URLError):
                raise exc.reason from None
            raise


def _origin(parsed):
    scheme = parsed.scheme.lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return scheme, (parsed.hostname or "").lower().rstrip("."), port


class _SafeRedirectHandler(request.HTTPRedirectHandler):
    """Preserve urllib redirect quoting/method/loop semantics while validating every hop."""

    def __init__(self, max_redirects=MAX_REDIRECTS):
        self.max_redirections = max_redirects

    def http_error_302(self, req, fp, code, msg, headers):
        loc = headers.get("location") or headers.get("uri")
        if loc is not None:
            scheme = urllib.parse.urlsplit(loc.strip()).scheme.lower()
            if scheme and scheme not in ("http", "https"):
                fp.close()
                raise URLError("refused posting scheme")
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            old_parsed = urllib.parse.urlsplit(req.full_url)
            new_parsed = validate_url(newurl)
        except URLError:
            fp.close()
            raise
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None and _origin(old_parsed) != _origin(new_parsed):
            new_req.headers = {
                k: v for k, v in new_req.headers.items()
                if k.lower() not in _CROSS_ORIGIN_STRIP
            }
        return new_req


class _LimitedResponse:
    """Wrap a urllib response to cap bytes read without breaking IncompleteRead or preallocating MAX_BYTES."""

    def __init__(self, resp, max_bytes):
        self._resp = resp
        self._max_bytes = max_bytes
        self._read_bytes = 0
        cl = resp.headers.get("Content-Length") if resp.headers is not None else None
        if cl is not None:
            try:
                if int(cl.strip()) > max_bytes:
                    resp.close()
                    raise URLError(f"response exceeds {max_bytes} byte limit")
            except ValueError:
                pass
        length = getattr(resp, "length", None)
        if length is not None and length > max_bytes:
            resp.close()
            raise URLError(f"response exceeds {max_bytes} byte limit")

    def _account(self, chunk):
        self._read_bytes += len(chunk)
        if self._read_bytes > self._max_bytes:
            self.close()
            raise URLError(f"response exceeds {self._max_bytes} byte limit")
        return chunk

    def read(self, amt=None):
        remaining = self._max_bytes - self._read_bytes
        if amt is None or amt < 0:
            length = getattr(self._resp, "length", None)
            if length is not None and not getattr(self._resp, "chunked", False):
                if length > remaining:
                    self.close()
                    raise URLError(f"response exceeds {self._max_bytes} byte limit")
                # Delegate full known-length read so HTTPResponse raises IncompleteRead on truncated bodies.
                return self._account(self._resp.read())
            parts = []
            while True:
                step = min(_READ_CHUNK, (self._max_bytes - self._read_bytes) + 1)
                chunk = self._resp.read(step)
                if not chunk:
                    break
                parts.append(self._account(chunk))
            return b"".join(parts)
        if amt == 0:
            return b""
        if amt <= _READ_CHUNK:
            return self._account(self._resp.read(min(amt, remaining + 1)))
        want = min(amt, remaining + 1)
        parts = []
        while want > 0:
            step = min(_READ_CHUNK, want)
            chunk = self._resp.read(step)
            if not chunk:
                break
            parts.append(self._account(chunk))
            want -= len(chunk)
        return b"".join(parts)

    def read1(self, amt=-1):
        remaining = self._max_bytes - self._read_bytes
        if amt < 0:
            cap = min(_READ_CHUNK, remaining + 1)
        else:
            cap = min(amt, remaining + 1)
        return self._account(self._resp.read1(cap))

    def readline(self, limit=-1):
        remaining = self._max_bytes - self._read_bytes
        cap = remaining + 1 if limit < 0 else min(limit, remaining + 1)
        return self._account(self._resp.readline(cap))

    def readlines(self, hint=-1):
        out = []
        while True:
            line = self.readline()
            if not line:
                break
            out.append(line)
        return out

    def __iter__(self):
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line

    def close(self):
        return self._resp.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __getattr__(self, name):
        return getattr(self._resp, name)


class _GuardedOpener:
    """OpenerDirector with DNS pinning, checked redirects, no proxies, and a response size cap."""

    def __init__(self, *, redirects=True, max_redirects=MAX_REDIRECTS, max_bytes=MAX_BYTES, handlers=()):
        self._max_bytes = max_bytes
        # No ProxyHandler, FileHandler, FTPHandler, DataHandler, or unchecked HTTPRedirectHandler.
        op = request.OpenerDirector()
        for handler in (_ValidateHandler(), _PublicHTTP(), request.HTTPErrorProcessor(),
                        request.HTTPDefaultErrorHandler(), request.UnknownHandler(), *handlers):
            op.add_handler(handler)
        if redirects:
            op.add_handler(_SafeRedirectHandler(max_redirects=max_redirects))
        self._op = op

    def open(self, fullurl, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
        req = fullurl if isinstance(fullurl, request.Request) else request.Request(fullurl, data=data)
        _check_no_proxy(req)
        validate_url(req.full_url)
        resp = self._op.open(req, timeout=timeout)
        return _LimitedResponse(resp, self._max_bytes)


def opener(*, redirects=True, max_redirects=MAX_REDIRECTS, max_bytes=MAX_BYTES, handlers=()):
    return _GuardedOpener(redirects=redirects, max_redirects=max_redirects, max_bytes=max_bytes, handlers=handlers)


def urlopen(req, *, timeout=30, redirects=True, max_redirects=MAX_REDIRECTS, max_bytes=MAX_BYTES):
    return opener(redirects=redirects, max_redirects=max_redirects, max_bytes=max_bytes).open(req, timeout=timeout)
