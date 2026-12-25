"""Pure helpers for toolkit/run/wf_messages.py (importable without a browser for unit tests)."""
import re
from urllib.parse import urlparse

_ROW_PATH_RE = re.compile(r"^/jobs/messages/([A-Za-z0-9_-]+)/?$")
_EMPTY_RE = re.compile(r"you don['\u2019]t have any ongoing conversations", re.I)
_SIGNED_OUT_RE = re.compile(r"\b(sign\s*in|log\s*in|forgot\s+(your\s+)?password)\b", re.I)
_MAX_ROW_TEXT = 300


def parse_rows(raw):
    """Filter raw {href, text} anchor dicts to conversation rows, dedup by id (first wins),
    collapse whitespace, and cap text at 300 chars."""
    seen = set()
    out = []
    for item in raw or []:
        href = (item.get("href") or "").strip()
        if not href:
            continue
        parsed = urlparse(href)
        if parsed.netloc and not parsed.netloc.lower().endswith("wellfound.com"):
            continue
        m = _ROW_PATH_RE.match(parsed.path)
        if not m:
            continue
        cid = m.group(1)
        if cid.lower() == "archived" or cid in seen:
            continue
        seen.add(cid)
        text = " ".join((item.get("text") or "").split())[:_MAX_ROW_TEXT]
        out.append({"id": cid, "href": href, "text": text})
    return out


def diff(rows, state, now_iso):
    """Compare parsed rows against saved state ({id: {first_seen, text}}).
    Returns (new_rows, updated_rows, new_state)."""
    new_state = {k: dict(v) for k, v in (state or {}).items()}
    new_rows = []
    updated_rows = []
    for row in rows or []:
        cid = row["id"]
        text = row["text"]
        if cid not in new_state:
            new_rows.append(row)
            new_state[cid] = {"first_seen": now_iso, "text": text}
        elif new_state[cid].get("text") != text:
            updated_rows.append(row)
            new_state[cid]["text"] = text
    return new_rows, updated_rows, new_state


def page_state(body_text, url):
    """Classify the Messages page when no conversation rows were found:
    'signed_out', 'empty', or 'unknown'."""
    u = (url or "").strip().lower()
    if u and "wellfound.com/jobs/messages" not in u:
        return "signed_out"
    body = body_text or ""
    if _EMPTY_RE.search(body):
        return "empty"
    if _SIGNED_OUT_RE.search(body):
        return "signed_out"
    return "unknown"
