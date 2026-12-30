"""Offline tests for toolkit/net_guard.py and all guarded posting fetchers (Centoist #12)."""
import contextlib
import http.client
import io
import os
from pathlib import Path
import socket
import ssl
import sys
import tracemalloc
import unittest
from unittest import mock
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

TK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TK / "tests"), str(TK), str(TK / "cli")]
import profile_fixture  # noqa: E402,F401  (sets CENTOIST_PROFILE before pipeline imports)
import ats_resolve  # noqa: E402
import board_jds  # noqa: E402
import boards_common  # noqa: E402
import net_guard  # noqa: E402
import stale  # noqa: E402
import wd_http  # noqa: E402

PUBLIC = "93.184.216.34"
PUBLIC2 = "93.184.216.35"
URL = "https://jobs.example.com/posting"
URL2 = "https://careers.example.org/role"
WD = "https://acme.wd1.myworkdayjobs.com/wday/cxs/acme/Careers/jobs"


def answers(*ips, port=443):
    return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]


def ok_resp(body=b"ok", extra_headers=""):
    hdr = f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n{extra_headers}\r\n".encode()
    return io.BytesIO(hdr + body)


def redirect_resp(location, code=302):
    if isinstance(location, bytes):
        loc = location
    else:
        loc = location.encode("latin-1")
    return io.BytesIO(b"HTTP/1.1 " + str(code).encode() + b" Found\r\nLocation: " + loc + b"\r\nContent-Length: 0\r\n\r\n")


def load_cli_funcs(name):
    """Load top-level function definitions from CLI modules that run argparse on import."""
    path = TK / "cli" / (name + ".py")
    ns = {"__file__": str(path), "__name__": name + "_test"}
    src = path.read_text(encoding="utf-8")
    for marker in ("\nap = argparse.ArgumentParser()", "\nfor url in sys.argv[1:]:"):
        if marker in src:
            src = src.split(marker)[0]
    with mock.patch.object(sys, "argv", [name]), mock.patch.object(sys, "path", sys.path.copy()):
        exec(compile(src, str(path), "exec"), ns)
    return ns


class NetGuardTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.dns = stack.enter_context(mock.patch.object(socket, "getaddrinfo", return_value=answers(PUBLIC)))
        self.socket = stack.enter_context(mock.patch.object(socket, "socket"))
        self.sock = self.socket.return_value
        self.tls = stack.enter_context(mock.patch.object(ssl.SSLContext, "wrap_socket", return_value=self.sock))
        self.sock.makefile.return_value = ok_resp(b"ok")

    def test_refuses_loopback_private_link_local_multicast_reserved_and_mapped(self):
        blocked_urls = [
            "http://127.0.0.1:9222/json",
            "http://localhost/",
            "http://localhost:9222/json",
            "http://LOCALHOST./",
            "http://sub.localhost/",
            "http://[::1]/",
            "http://[::1]:9222/json",
            "http://[::ffff:127.0.0.1]/",
            "http://[::ffff:7f00:1]/",
            "http://[::ffff:10.0.0.5]/",
            "http://[::ffff:169.254.169.254]/",
            "http://[::ffff:192.168.1.1]/",
            "http://169.254.169.254/",
            "http://10.0.0.5/",
            "http://172.16.0.1/",
            "http://192.168.1.1/",
            "http://0.0.0.0/",
            "http://[::]/",
            "http://100.64.0.1/",
            "http://224.0.0.1/",
            "http://240.0.0.1/",
            "http://255.255.255.255/",
            "http://[fc00::1]/",
            "http://[fd00::1]/",
            "http://[fe80::1]/",
            "http://[ff02::1]/",
            "http://[2002:7f00:1::1]/",
            "http://[64:ff9b::127.0.0.1]/",
        ]
        for url in blocked_urls:
            with self.subTest(url=url), self.assertRaises(URLError):
                net_guard.urlopen(url, timeout=2)
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_refuses_decimal_octal_hex_short_and_idna_ip_literals(self):
        obfuscated = [
            "http://2130706433/",
            "http://2130706433:9222/json",
            "http://0177.0.0.1/",
            "http://017700000001/",
            "http://0x7f000001/",
            "http://0x7f.0.0.1/",
            "http://0x7f.1/",
            "http://127.1/",
            "http://127.0.1/",
            "http://0/",
            "http://012.0.0.5/",
            "http://127\u30020\u30020\u30021/",
        ]
        for url in obfuscated:
            with self.subTest(url=url), self.assertRaises(URLError):
                net_guard.urlopen(url, timeout=2)
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_refuses_userinfo_tricks(self):
        tricks = [
            "http://example.com@127.0.0.1/",
            "http://example.com:80@127.0.0.1:9222/json",
            "http://example.com\\@127.0.0.1/",
            "https://user:pass@jobs.example.com/posting",
        ]
        for url in tricks:
            with self.subTest(url=url), self.assertRaises(URLError):
                net_guard.urlopen(url, timeout=2)
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_refuses_unsafe_schemes(self):
        for url in (
            "file:///etc/passwd",
            "file:///C:/Windows/win.ini",
            "ftp://jobs.example.com/a",
            "gopher://127.0.0.1:70/_GET",
            "data:text/plain,hello",
            "javascript:alert(1)",
        ):
            with self.subTest(url=url), self.assertRaises(URLError):
                net_guard.urlopen(url, timeout=2)
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_refuses_public_host_resolving_to_private_or_mixed_dns(self):
        bad_answers = [
            [],
            answers("127.0.0.1"),
            answers("10.0.0.5"),
            answers("169.254.169.254"),
            answers("192.168.1.1"),
            answers("::1"),
            answers("::ffff:127.0.0.1"),
            answers("64:ff9b::127.0.0.1"),
            answers(PUBLIC, "10.1.2.3"),
            answers("::1", PUBLIC),
        ]
        for response in bad_answers:
            self.dns.return_value = response
            with self.subTest(response=response):
                with self.assertRaises(URLError) as ctx:
                    net_guard.urlopen(URL, timeout=2)
                self.assertNotIn("<urlopen error <urlopen error", str(ctx.exception))
                self.assertIn("non-public posting address", str(ctx.exception))
                st, _ = stale.get(URL)
                self.assertIn("non-public posting address", st)
                self.assertEqual(stale.check({"url": URL}, "unused")[:2], ("page", "?"))
                with self.assertRaises(URLError):
                    board_jds.get(URL)
                with self.assertRaises(URLError):
                    wd_http._direct(WD, b"{}", 3)
        self.socket.assert_not_called()

    def test_refuses_redirects_to_private_hosts_literals_userinfo_or_bad_schemes(self):
        targets = [
            "http://127.0.0.1:9222/json",
            "http://localhost/",
            "http://[::1]/",
            "http://[::ffff:127.0.0.1]/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/",
            "http://192.168.1.1/",
            "http://0.0.0.0/",
            "http://2130706433/",
            "http://0177.0.0.1/",
            "http://0x7f000001/",
            "http://example.com@127.0.0.1/",
            "//127.0.0.1:9222/json",
            "file:///etc/passwd",
            "ftp://other.example.org/list",
            "gopher://127.0.0.1:70/",
        ]
        for target in targets:
            self.dns.reset_mock()
            self.socket.reset_mock()
            self.sock.connect.reset_mock()
            self.dns.return_value = answers(PUBLIC)
            self.sock.makefile.side_effect = [redirect_resp(target)]
            with self.subTest(target=target), self.assertRaises(URLError) as ctx:
                ats_resolve.req(URL)
            self.assertNotIsInstance(ctx.exception, HTTPError)
            self.sock.connect.assert_called_once_with((PUBLIC, 443))

    def test_per_hop_redirect_validation_rejects_before_second_open(self):
        # Proves _SafeRedirectHandler validates each hop itself before dispatching a second OpenerDirector.open().
        cases = [
            ("ftp://other.example.org/list", "refused posting scheme"),
            ("https://user:pass@careers.example.org/role", "refused posting userinfo"),
            ("http://127.0.0.1:9222/json", "non-public posting address"),
            ("http://localhost/admin", "refused posting host"),
        ]
        for target, expected_msg in cases:
            self.sock.connect.reset_mock()
            self.sock.makefile.side_effect = [redirect_resp(target)]
            op = net_guard.opener()
            with self.subTest(target=target), mock.patch.object(op._op, "open", wraps=op._op.open) as open_spy:
                with self.assertRaises(URLError) as ctx:
                    op.open(URL, timeout=5)
                self.assertNotIsInstance(ctx.exception, HTTPError)
                self.assertIn(expected_msg, str(ctx.exception))
                self.assertEqual(open_spy.call_count, 1)
                self.sock.connect.assert_called_once_with((PUBLIC, 443))

    def test_refuses_redirect_to_public_host_whose_dns_is_private(self):
        self.sock.makefile.side_effect = [redirect_resp("/next"), redirect_resp("https://internal.example.org/secret")]
        self.dns.side_effect = [answers(PUBLIC), answers(PUBLIC), answers("10.0.0.5")]
        with self.assertRaises(URLError):
            ats_resolve.req(URL)
        self.assertEqual(self.sock.connect.call_args_list, [mock.call((PUBLIC, 443))] * 2)
        self.assertEqual(self.dns.call_args.args[:2], ("internal.example.org", 443))

    def test_dns_rebinding_uses_pinned_address_and_blocks_rebound_hop(self):
        # First DNS answer is public, second is loopback: the first request must resolve once and connect
        # directly to the pinned public IP without re-querying DNS.
        self.dns.side_effect = [answers(PUBLIC), answers("127.0.0.1")]
        with net_guard.urlopen(URL, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b"ok")
        self.dns.assert_called_once_with("jobs.example.com", 443, type=socket.SOCK_STREAM)
        self.sock.connect.assert_called_once_with((PUBLIC, 443))
        self.assertEqual(self.tls.call_args.kwargs["server_hostname"], "jobs.example.com")
        self.assertIn(b"Host: jobs.example.com", self.sock.sendall.call_args.args[0])

        # A subsequent fetch (or redirect hop) after DNS rebinds to 127.0.0.1 is refused before connect.
        self.sock.connect.reset_mock()
        with self.assertRaises(URLError):
            net_guard.urlopen(URL, timeout=5)
        self.sock.connect.assert_not_called()

    def test_public_https_with_redirect_to_another_public_host_allowed(self):
        self.dns.side_effect = [answers(PUBLIC), answers(PUBLIC2)]
        self.sock.makefile.side_effect = [redirect_resp(URL2), ok_resp(b"role details")]
        req = urllib_request.Request(URL, headers={"User-Agent": "Mozilla/5.0", "Authorization": "Bearer secret"})
        req.add_unredirected_header("x-api-key", "topsecret")
        with net_guard.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.geturl(), URL2)
            self.assertEqual(resp.read(), b"role details")
        self.assertEqual([c.args[0] for c in self.dns.call_args_list], ["jobs.example.com", "careers.example.org"])
        self.assertEqual(self.sock.connect.call_args_list, [mock.call((PUBLIC, 443)), mock.call((PUBLIC2, 443))])
        self.assertEqual([c.kwargs["server_hostname"] for c in self.tls.call_args_list],
                         ["jobs.example.com", "careers.example.org"])
        second_wire = self.sock.sendall.call_args_list[1].args[0]
        self.assertIn(b"Host: careers.example.org", second_wire)
        self.assertNotIn(b"Authorization", second_wire)
        self.assertNotIn(b"topsecret", second_wire)

    def test_redirect_location_with_spaces_and_raw_utf8_percent_encoded(self):
        # Spaces and raw UTF-8 bytes in redirect Location must be percent-encoded like stdlib urllib.
        self.sock.makefile.side_effect = [redirect_resp("/jobs/Software Engineer"), ok_resp(b"ok1")]
        with net_guard.urlopen(URL, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.geturl(), "https://jobs.example.com/jobs/Software%20Engineer")
            self.assertEqual(resp.read(), b"ok1")
        self.assertIn(b"GET /jobs/Software%20Engineer HTTP/1.1", self.sock.sendall.call_args_list[1].args[0])

        self.sock.sendall.reset_mock()
        self.sock.makefile.side_effect = [redirect_resp(b"/jobs/ing\xc3\xa9nieur"), ok_resp(b"ok2")]
        with net_guard.urlopen(URL, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.geturl(), "https://jobs.example.com/jobs/ing%C3%A9nieur")
            self.assertEqual(resp.read(), b"ok2")
        self.assertIn(b"GET /jobs/ing%C3%A9nieur HTTP/1.1", self.sock.sendall.call_args_list[1].args[0])

    def test_post_307_and_308_do_not_resend_body(self):
        for code in (307, 308):
            self.sock.connect.reset_mock()
            self.sock.makefile.side_effect = [redirect_resp(URL2, code=code)]
            req = urllib_request.Request(URL, data=b'{"q":"test"}', headers={"Content-Type": "application/json"})
            with self.subTest(code=code), self.assertRaises(HTTPError) as ctx:
                net_guard.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, code)
            ctx.exception.close()
            self.sock.connect.assert_called_once_with((PUBLIC, 443))

    def test_ats_resolve_final_url_preserves_public_redirect(self):
        self.dns.side_effect = [answers(PUBLIC), answers(PUBLIC2)]
        self.sock.makefile.side_effect = [redirect_resp(URL2), ok_resp(b"ok")]
        self.assertEqual(ats_resolve.final_url(URL), URL2)

    def test_ignores_proxy_environment_and_rejects_http_and_https_request_proxy(self):
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:8888", "HTTPS_PROXY": "http://127.0.0.1:8888"}):
            self.assertEqual(stale.get(URL), (200, b"ok"))
        self.sock.connect.assert_called_once_with((PUBLIC, 443))

        self.dns.reset_mock()
        self.socket.reset_mock()
        for url, proxy_type in (("http://jobs.example.com/posting", "http"), (URL, "https")):
            req = urllib_request.Request(url)
            req.set_proxy("proxy.example.org:8080", proxy_type)
            with self.subTest(proxy_type=proxy_type), self.assertRaises(URLError) as ctx:
                net_guard.urlopen(req, timeout=2)
            self.assertIn("proxy not allowed", str(ctx.exception))
        self.dns.assert_not_called()
        self.socket.assert_not_called()

    def test_redirect_cap_default_allows_six_hops_and_caps_over_limit(self):
        self.assertEqual(net_guard.MAX_REDIRECTS, 10)
        # 6 hops succeed under the default 10-redirect cap (matching origin/main).
        self.sock.makefile.side_effect = [redirect_resp(f"https://jobs.example.com/hop/{i}") for i in range(6)] + [ok_resp(b"end")]
        with net_guard.urlopen(URL, timeout=5) as resp:
            self.assertEqual(resp.read(), b"end")
        self.assertEqual(self.sock.connect.call_count, 7)

        # Exceeding max_redirects raises URLError (HTTPError).
        self.sock.connect.reset_mock()
        self.sock.makefile.side_effect = [redirect_resp(f"https://jobs.example.com/hop/{i}") for i in range(5)]
        with self.assertRaises(URLError):
            net_guard.urlopen(URL, timeout=5, max_redirects=2)
        self.assertEqual(self.sock.connect.call_count, 3)

    def test_response_size_cap_incomplete_read_and_chunked_memory(self):
        self.assertGreaterEqual(net_guard.MAX_BYTES, 64 * 1024 * 1024)

        # Content-Length exceeding limit is rejected before reading.
        self.sock.makefile.return_value = ok_resp(b"0123456789")
        with self.assertRaises(URLError):
            net_guard.urlopen(URL, timeout=5, max_bytes=5)

        # Unannounced body length exceeding limit is rejected on read.
        self.sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\n\r\n0123456789")
        with net_guard.urlopen(URL, timeout=5, max_bytes=5) as resp:
            with self.assertRaises(URLError):
                resp.read()

        # Exact boundary passes.
        self.sock.makefile.return_value = ok_resp(b"12345")
        with net_guard.urlopen(URL, timeout=5, max_bytes=5) as resp:
            self.assertEqual(resp.read(), b"12345")

        # Body truncated short of Content-Length raises IncompleteRead like origin/main.
        self.sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nabcd")
        with net_guard.urlopen(URL, timeout=5) as resp:
            with self.assertRaises(http.client.IncompleteRead) as ctx:
                resp.read()
        self.assertEqual((ctx.exception.partial, ctx.exception.expected), (b"abcd", 6))

        # Unannounced-length read uses chunks and does not preallocate MAX_BYTES.
        payload = b"x" * 1000
        self.sock.makefile.return_value = io.BytesIO(b"HTTP/1.1 200 OK\r\n\r\n" + payload)
        tracemalloc.start()
        try:
            with net_guard.urlopen(URL, timeout=5) as resp:
                got = resp.read()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(got, payload)
        self.assertLess(peak, 512 * 1024)

    def test_stale_keeps_consent_enforcement_across_redirects(self):
        self.sock.makefile.side_effect = [redirect_resp("https://www.linkedin.com/jobs/view/123456789")]
        with self.assertRaises(SystemExit) as ctx:
            stale.get(URL)
        self.assertIn("LinkedIn", str(ctx.exception))
        self.sock.connect.assert_called_once_with((PUBLIC, 443))

    def test_freehire_head_reads_location_without_following(self):
        self.sock.makefile.side_effect = [redirect_resp(URL)]
        self.assertEqual(boards_common.fh_resolve("https://freehire.me/api/v1/go/acme-role"), URL)
        self.assertEqual(self.dns.call_count, 1)
        self.assertEqual(self.sock.connect.call_count, 1)

    def test_all_cli_posting_fetchers_use_guard(self):
        self.dns.return_value = answers("10.0.0.5")
        oracle_url = "https://internal.example.com/hcmUI/CandidateExperience/en/sites/main/job/123"
        wd_alive_ns = load_cli_funcs("wd_alive")
        self.assertTrue(wd_alive_ns["check"]({"url": oracle_url})[2].startswith("ERR"))

        vc_ns = load_cli_funcs("vc_boards")
        with mock.patch.object(vc_ns["_profile"], "dice_consent", return_value=True):
            with self.assertRaises(URLError):
                vc_ns["dice_detail"](URL)
        with self.assertRaises(URLError):
            vc_ns["_yc_page"]("/jobs/acme")
        with self.assertRaises(URLError):
            vc_ns["sequoia"](1)

        with self.assertRaises(URLError):
            boards_common._fh("/jobs/find", {"url": URL})
        with self.assertRaises(URLError):
            load_cli_funcs("freehire_check")["get"]("/jobs/find?url=acme")
        self.socket.assert_not_called()

    def test_wd_http_has_no_browser_fallback(self):
        self.assertFalse(hasattr(wd_http, "_browser"))


if __name__ == "__main__":
    unittest.main()
