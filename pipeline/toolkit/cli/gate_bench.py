"""Static HTML DOM benchmark for the pre-submit gate (GATE_JS + gate_check).

Starts a separate headless Edge, Chrome, or Chromium process with a throwaway --user-data-dir on a free
localhost port (never 9222 or 9223 and never attaching to an existing browser), serves the static forms in
toolkit/tests/gate_bench/ over a local HTTP server, evaluates GATE_JS in each page, and checks gate_check()
against each form's JSON manifest.

Run from pipeline/:
    python -I -X utf8 toolkit/cli/gate_bench.py [--verbose] [--case SUBSTR] [--json]
"""
import argparse
import builtins
import functools
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CLI_DIR = Path(__file__).resolve().parent
TOOLKIT_DIR = CLI_DIR.parent
BENCH_DIR = TOOLKIT_DIR / "tests" / "gate_bench"
FORBIDDEN_PORTS = frozenset({9222, 9223})

for _p in (str(CLI_DIR), str(TOOLKIT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


DEFAULT_SETTINGS = {
    "salary": {"minimum": 85000, "rule": "range"},
    "tracks": ["backend", "ml"],
    "track_labels": {"backend": "Backend", "ml": "ML"},
}

SAMPLE_PROFILE = {
    "profile": {
        "first_name": "Alex",
        "last_name": "Rivera",
        "full_name": "Alex Rivera",
        "preferred_first_name": "Alex",
        "email": "alex.rivera@example.com",
        "phone": "(217) 555-0100",
        "city": "Springfield",
        "state": "IL",
        "state_name": "Illinois",
        "country": "United States",
        "location": "Springfield, IL",
        "location_typed": "Springfield",
        "location_option": "Springfield, Illinois, United States",
    },
    "address": {
        "address1": "123 Example Street",
        "city": "Springfield",
        "state": "IL",
        "state_name": "Illinois",
        "zip": "62701",
        "country": "United States",
    },
    "rules": [
        {
            "q": r"without (\S+ ){0,6}sponsorship|without requiring",
            "src": "authorized without sponsorship",
            "text": "Yes",
            "a": [r"^yes\b"],
        },
        {
            "q": r"sponsor|visa (status|support)|h-?1b",
            "not": r"\bcitizen|without",
            "src": "sponsorship",
            "text": "No",
            "a": [
                r"^no\b",
                r"\b(do not|don'?t|not|no)\b.{0,30}\b(require|need)",
                r"\bno\b.{0,12}sponsorship",
                r"^not now,? (or|nor) in the future",
            ],
            "avoid": (
                r"^yes\b|^sponsorship|\bi (will |would )?(require|need)\b"
                r"|\bbut (in the future|later)|^in the future|\bmay (require|need)"
            ),
        },
        {
            "q": r"authori[sz]|eligible|legally|right to work|permitted to work",
            "not": r"sponsor|citizen",
            "src": "work authorization",
            "text": "Yes",
            "a": [r"^yes\b", r"authori[sz]ed"],
            "avoid": r"^no\b|not authori[sz]ed|^sponsorship|\bi (will |would )?(require|need)\b.{0,30}sponsor",
        },
        {
            "q": r"\bcitizen|green card|permanent resident",
            "src": "citizenship",
            "text": "Yes",
            "a": [r"^yes\b", r"^(i am )?(a )?u\.?s\.? citizen\b", r"^citizen\b(?! of another)"],
        },
    ],
    "eeo": {},
    "employment": [],
    "education": [],
}

NONCITIZEN_PROFILE = json.loads(json.dumps(SAMPLE_PROFILE))
NONCITIZEN_PROFILE["rules"][3] = {
    "q": r"\bcitizen|green card|permanent resident",
    "src": "citizenship",
    "text": "No",
    "a": [
        r"^no\b",
        r"^non-?citizen",
        r"^not (a )?(u\.?s\.? )?citizen",
        r"^citizen of another country",
        r"^none of the above",
        r"\bvisa holder\b",
    ],
}


def find_browser():
    """Return the detected headless browser executable (honoring CENTOIST_BROWSER), or None."""
    import cover_letter_pdf as clp

    try:
        return clp.browser()
    except SystemExit:
        return None


def _pick_free_port():
    """Pick a free localhost TCP port that is never 9222 or 9223."""
    for _ in range(32):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port not in FORBIDDEN_PORTS:
            return port
    raise RuntimeError("Could not allocate a free localhost port outside 9222/9223")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()


class _QuietHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def _start_static_server(directory):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = _QuietHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


class _HeadlessBrowser:
    """Dedicated headless Chromium/Edge session on a fresh port and throwaway profile."""

    def __init__(self, browser_exe):
        import cover_letter_pdf as clp

        self.browser_exe = browser_exe
        self.port = _pick_free_port()
        if self.port in FORBIDDEN_PORTS:
            raise RuntimeError(f"Refused forbidden debugging port {self.port}")
        self.user_data_dir = tempfile.mkdtemp(prefix="gate-bench-browser-")
        clp.seed_profile(self.user_data_dir)
        self.proc = None
        self.ws = None
        self._msg_id = 0
        self._no_password_probe = clp.NO_PASSWORD_PROBE

    def start(self, timeout=20.0):
        import websockets.sync.client as ws_client

        args = [
            self.browser_exe,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--mute-audio",
            "--window-size=1280,900",
            self._no_password_probe,
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.user_data_dir}",
            "about:blank",
        ]
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url = self._wait_for_target(timeout=timeout)
        self.ws = ws_client.connect(ws_url, max_size=32 * 1024 * 1024, open_timeout=10, close_timeout=5)
        self._send("Page.enable")
        self._send("Runtime.enable")

    def _wait_for_target(self, timeout):
        deadline = time.monotonic() + timeout
        list_url = f"http://127.0.0.1:{self.port}/json/list"
        last_err = ""
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Headless browser exited early with code {self.proc.returncode}")
            try:
                with urllib.request.urlopen(list_url, timeout=2) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                for t in targets:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        return t["webSocketDebuggerUrl"]
            except (OSError, ValueError, urllib.error.URLError) as exc:
                last_err = str(exc)
            time.sleep(0.1)
        raise RuntimeError(f"Headless browser CDP endpoint on port {self.port} did not become ready ({last_err})")

    def _send(self, method, params=None, timeout=15.0):
        self._msg_id += 1
        cid = self._msg_id
        self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        deadline = time.monotonic() + timeout
        while True:
            rem = max(0.05, deadline - time.monotonic())
            raw = self.ws.recv(timeout=rem)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} failed: {msg['error']}")
                return msg.get("result", {})

    def _wait_for_event(self, event_name, timeout=15.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rem = max(0.05, deadline - time.monotonic())
            try:
                raw = self.ws.recv(timeout=rem)
            except TimeoutError:
                break
            msg = json.loads(raw)
            if msg.get("method") == event_name:
                return msg.get("params", {})
        raise RuntimeError(f"Timed out waiting for CDP event {event_name}")

    def navigate_and_eval(self, url, expression):
        self._msg_id += 1
        cid = self._msg_id
        self.ws.send(json.dumps({"id": cid, "method": "Page.navigate", "params": {"url": url}}))
        got_reply = False
        got_load = False
        deadline = time.monotonic() + 15.0
        while not (got_reply and got_load):
            rem = max(0.05, deadline - time.monotonic())
            msg = json.loads(self.ws.recv(timeout=rem))
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"Page.navigate failed: {msg['error']}")
                got_reply = True
            elif msg.get("method") == "Page.loadEventFired":
                got_load = True

        # Ensure the document and any same-origin iframes have finished loading.
        ready_js = (
            "(() => {"
            "  if (document.readyState !== 'complete') return false;"
            "  for (const f of document.querySelectorAll('iframe')) {"
            "    try { if (!f.contentDocument || f.contentDocument.readyState !== 'complete') return false; } catch (e) {}"
            "  }"
            "  return true;"
            "})()"
        )
        for _ in range(30):
            res = self._send("Runtime.evaluate", {"expression": ready_js, "returnByValue": True})
            if res.get("result", {}).get("value") is True:
                break
            time.sleep(0.05)

        res = self._send("Runtime.evaluate", {"expression": expression, "returnByValue": True})
        if "exceptionDetails" in res:
            raise RuntimeError(f"GATE_JS threw in page {url}: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def close(self):
        if self.ws is not None:
            try:
                self._send("Browser.close", timeout=2.0)
            except Exception:  # noqa: BLE001 (best-effort clean shutdown)
                pass
            try:
                self.ws.close()
            except Exception:  # noqa: BLE001
                pass
            self.ws = None
        if self.proc is not None:
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    if sys.platform.startswith("win"):
                        subprocess.run(
                            ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                    else:
                        self.proc.kill()
                    self.proc.wait(timeout=3)
            self.proc = None
        if self.user_data_dir and os.path.exists(self.user_data_dir):
            for _ in range(10):
                try:
                    shutil.rmtree(self.user_data_dir)
                    break
                except OSError:
                    time.sleep(0.1)


def _category(line):
    return str(line).split(":", 1)[0].strip()


def _profile_for(manifest):
    variant = manifest.get("profile_variant", "sample")
    base = json.loads(json.dumps(NONCITIZEN_PROFILE if variant == "noncitizen" else SAMPLE_PROFILE))
    override = manifest.get("profile_override") or {}
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k].update(v)
        else:
            base[k] = v
    return base


def _settings_for(manifest):
    base = json.loads(json.dumps(DEFAULT_SETTINGS))
    override = manifest.get("settings_override") or {}
    base.update(override)
    return base


def _load_gate_module():
    for name in ("js", "page_info", "cdp", "attach", "wait"):
        if not hasattr(builtins, name):
            setattr(builtins, name, lambda *a, **k: None)
    import gate as g
    return g


def load_manifests(bench_dir=BENCH_DIR, case_filter=None):
    bench_dir = Path(bench_dir)
    out = []
    for path in sorted(bench_dir.glob("*.json")):
        m = json.loads(path.read_text(encoding="utf-8"))
        if case_filter and case_filter.lower() not in m["id"].lower():
            continue
        out.append(m)
    return out


def classify(manifest, fails, warns):
    exp_fails = sorted(set(manifest.get("expected_fails") or []))
    got_fails = sorted({_category(f) for f in fails})
    got_warns = sorted({_category(w) for w in warns})
    exp_warns = manifest.get("expected_warns")
    known_miss = bool(manifest.get("known_miss"))

    if not exp_fails:
        if got_fails:
            return "FALSE BLOCK", got_fails, got_warns
        if exp_warns is not None and sorted(set(exp_warns)) != got_warns:
            return "WARN MISMATCH", got_fails, got_warns
        return "CLEAN", got_fails, got_warns

    extra_fails = set(got_fails) - set(exp_fails)
    missing_fails = set(exp_fails) - set(got_fails)
    if extra_fails:
        return "FALSE BLOCK", got_fails, got_warns
    if missing_fails:
        return ("KNOWN MISS" if known_miss else "MISS"), got_fails, got_warns
    if known_miss:
        return "FIXED", got_fails, got_warns
    if exp_warns is not None and not set(exp_warns).issubset(set(got_warns)):
        return "WARN MISMATCH", got_fails, got_warns
    return "CATCH", got_fails, got_warns


def run_benchmark(bench_dir=BENCH_DIR, case_filter=None, browser_exe=None):
    """Run all benchmark manifests against a dedicated headless browser.

    Returns a dict with keys: results, summary, elapsed_s, browser.
    """
    browser_exe = browser_exe or find_browser()
    if not browser_exe:
        raise SystemExit(
            "No Microsoft Edge, Google Chrome or Chromium found. Set CENTOIST_BROWSER to the executable."
        )

    manifests = load_manifests(bench_dir=bench_dir, case_filter=case_filter)
    if not manifests:
        raise SystemExit(f"No benchmark manifests found in {bench_dir}")

    import profile as _profile

    gate = _load_gate_module()

    form_answers_path = _profile.FORM_ANSWERS
    settings_path = _profile.PROFILE / "settings.json"
    saved_answers = form_answers_path.read_bytes() if form_answers_path.exists() else None
    saved_settings = settings_path.read_bytes() if settings_path.exists() else None

    server, http_port = _start_static_server(bench_dir)
    browser = _HeadlessBrowser(browser_exe)
    t0 = time.monotonic()
    results = []
    try:
        browser.start()
        for m in manifests:
            form_answers_path.parent.mkdir(parents=True, exist_ok=True)
            form_answers_path.write_text(json.dumps(_profile_for(m)), encoding="utf-8")
            settings_path.write_text(json.dumps(_settings_for(m)), encoding="utf-8")

            url = f"http://127.0.0.1:{http_port}/{m['html']}"
            raw = browser.navigate_and_eval(url, gate.GATE_JS)
            data = json.loads(raw or "{}")
            data["tiers"] = [tuple(t) for t in (m.get("tiers") or [])]
            data["tiers_unknown"] = bool(m.get("tiers_unknown", False))
            data["posting_locs"] = list(m.get("posting_locs") or [])

            # Mirror gate()'s read-only review page fallback (gate.py line 947).
            if not any(gate._SPONSOR.search(q["q"]) or gate._AUTH.search(q["q"]) for q in data.get("qa", [])):
                data["qa"] = data.get("qa", []) + gate.review_qa(data.get("body", ""))

            fm = dict(m.get("frontmatter") or {})
            jd = str(m.get("jd") or "")
            notes = str(m.get("notes") or "")
            company = str(fm.get("company") or "")
            drafts = [tuple(d) for d in (m.get("drafts") or [])]

            fails, warns = gate.gate_check(fm, jd, notes, data, company=company, drafts=drafts)
            status, got_fails, got_warns = classify(m, fails, warns)
            results.append(
                {
                    "id": m["id"],
                    "ats": m.get("ats", ""),
                    "kind": m.get("kind", ""),
                    "expected_fails": sorted(set(m.get("expected_fails") or [])),
                    "expected_warns": sorted(set(m.get("expected_warns") or [])),
                    "got_fails": got_fails,
                    "got_warns": got_warns,
                    "fails": fails,
                    "warns": warns,
                    "status": status,
                    "known_miss": bool(m.get("known_miss")),
                    "known_miss_reason": m.get("known_miss_reason", ""),
                    "qa_count": len(data.get("qa", [])),
                    "blank_count": len(data.get("blank", [])),
                    "honey_count": len(data.get("honey", [])),
                    "files": list(data.get("files", [])),
                }
            )
    finally:
        browser.close()
        server.shutdown()
        server.server_close()
        if saved_answers is None:
            form_answers_path.unlink(missing_ok=True)
        else:
            form_answers_path.write_bytes(saved_answers)
        if saved_settings is None:
            settings_path.unlink(missing_ok=True)
        else:
            settings_path.write_bytes(saved_settings)

    elapsed_s = time.monotonic() - t0
    clean_total = sum(1 for r in results if r["kind"] == "clean")
    clean_pass = sum(1 for r in results if r["status"] == "CLEAN")
    seeded_total = sum(1 for r in results if r["kind"] != "clean")
    caught = sum(1 for r in results if r["status"] == "CATCH")
    known_misses = sum(1 for r in results if r["status"] == "KNOWN MISS")
    unexpected_misses = sum(1 for r in results if r["status"] == "MISS")
    false_blocks = sum(1 for r in results if r["status"] == "FALSE BLOCK")
    warn_mismatches = sum(1 for r in results if r["status"] == "WARN MISMATCH")
    fixed = sum(1 for r in results if r["status"] == "FIXED")

    summary = {
        "total": len(results),
        "clean_total": clean_total,
        "clean_pass": clean_pass,
        "seeded_total": seeded_total,
        "caught": caught,
        "known_misses": known_misses,
        "unexpected_misses": unexpected_misses,
        "false_blocks": false_blocks,
        "warn_mismatches": warn_mismatches,
        "fixed": fixed,
        "ok": (unexpected_misses == 0 and false_blocks == 0 and warn_mismatches == 0),
    }
    return {
        "results": results,
        "summary": summary,
        "elapsed_s": elapsed_s,
        "browser": browser_exe,
    }


def format_table(report, verbose=False):
    rows = []
    for r in report["results"]:
        exp = ",".join(r["expected_fails"]) if r["expected_fails"] else "PASS"
        got = ",".join(r["got_fails"]) if r["got_fails"] else "PASS"
        if r["expected_warns"]:
            exp += f" (W:{','.join(r['expected_warns'])})"
        if r["got_warns"]:
            got += f" (W:{','.join(r['got_warns'])})"
        rows.append((r["id"], r["ats"], exp, got, r["status"]))

    headers = ("form", "ats", "expected", "got", "result")
    widths = [max(len(h), *(len(row[i]) for row in rows)) for i, h in enumerate(headers)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    lines = [fmt.format(*headers), "  ".join("-" * w for w in widths)]
    for row, r in zip(rows, report["results"]):
        lines.append(fmt.format(*row))
        if verbose:
            for f in r["fails"]:
                lines.append(f"    FAIL {f}")
            for w in r["warns"]:
                lines.append(f"    WARN {w}")
            if r["status"] == "KNOWN MISS" and r["known_miss_reason"]:
                lines.append(f"    NOTE {r['known_miss_reason']}")

    s = report["summary"]
    lines.append("")
    lines.append(
        f"Summary: {s['total']} forms | clean {s['clean_pass']}/{s['clean_total']} | "
        f"caught {s['caught']}/{s['seeded_total']} | known misses {s['known_misses']} | "
        f"misses {s['unexpected_misses']} | false blocks {s['false_blocks']} | "
        f"warn mismatches {s['warn_mismatches']} | {report['elapsed_s']:.2f}s"
    )
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the static HTML DOM benchmark for the pre-submit gate.")
    ap.add_argument("--verbose", "-v", action="store_true", help="Print individual FAIL/WARN lines per form")
    ap.add_argument("--case", help="Run only manifests whose id contains this substring")
    ap.add_argument("--json", action="store_true", help="Emit JSON report instead of the table")
    args = ap.parse_args(argv)

    tmp_profile = tempfile.mkdtemp(prefix="gate-bench-profile-")
    try:
        os.environ["CENTOIST_PROFILE"] = tmp_profile
        pdir = Path(tmp_profile)
        (pdir / "settings.json").write_text(json.dumps(DEFAULT_SETTINGS), encoding="utf-8")
        (pdir / "form-answers.json").write_text(json.dumps(SAMPLE_PROFILE), encoding="utf-8")

        report = run_benchmark(case_filter=args.case)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(format_table(report, verbose=args.verbose))
        return 0 if report["summary"]["ok"] else 1
    finally:
        shutil.rmtree(tmp_profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
