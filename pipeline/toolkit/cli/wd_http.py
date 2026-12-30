"""Pace Workday CXS calls (WD_GAP, default 3 seconds). Retry 429 responses with backoff
(WD_RETRIES, default 2). After exhaustion, stop Workday requests for this process.
"""
import atexit
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")
_COUNT = {"calls": 0, "refused": 0, "retried": 0}
_LAST = [0.0]
_STOPPED = False


def stopped():
    return _STOPPED


def wd_headers(url, json_body=False):
    m = re.match(r"(https://[^/]+)(?:/wday/cxs/[^/]+/([^/]+))?", url)
    origin = m.group(1) if m else ""
    site = m.group(2) if m and m.group(2) else ""
    h = {"User-Agent": UA, "Accept": "application/json", "Accept-Language": "en-US",
         "Origin": origin, "Referer": "%s/%s" % (origin, site) if site else origin + "/"}
    if json_body:
        h["Content-Type"] = "application/json"
    return h


def tally(status):
    """Kept for callers that make their own request."""
    _COUNT["calls"] += 1
    if status == 429:
        _COUNT["refused"] += 1


def _pace():
    gap = float(os.environ.get("WD_GAP", "3"))
    wait = _LAST[0] + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _LAST[0] = time.time()


def _direct(url, data, timeout):
    req = urllib.request.Request(url, data=data, headers=wd_headers(url, json_body=data is not None))
    try:
        with net_guard.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def wd_request(url, data=None, timeout=20):
    """(status, body bytes) for a Workday CXS url; data is a JSON body (bytes) for a POST, or None for a GET."""
    global _STOPPED
    if stopped():
        return 429, b""
    status, body = None, b""
    for attempt in range(max(0, int(os.environ.get("WD_RETRIES", "2"))) + 1):
        if attempt:
            _COUNT["retried"] += 1
            time.sleep(6 * 2 ** (attempt - 1))
        _pace()
        status, body = _direct(url, data, timeout)
        tally(status)
        if status != 429:
            return status, body
    _STOPPED = True
    return status, body


def wd_json(url, data=None, timeout=20):
    status, body = wd_request(url, data, timeout)
    if status != 200:
        raise urllib.error.HTTPError(url, status, "HTTP %s" % status, None, None)
    return json.loads(body)


@atexit.register
def _report():
    c = _COUNT
    if c["refused"]:
        print("workday: %d calls, %d refused (429), %d retried%s" % (
            c["calls"], c["refused"], c["retried"], ", stopped for this run" if stopped() else ""), file=sys.stderr)
