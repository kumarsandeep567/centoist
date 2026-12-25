"""Record submitted answers per job for later review.

Two layers:
  * the full log, `pipeline/.form-log/<job file stem>.jsonl` (gitignored, refused by the pre-commit hook): one JSON
    line per gate run or hand-recorded page, every question and answer as read;
  * the job file's "Answers sent" block (tracked), written by `set_status.py ... submitted` or
    `cli/answers_sent.py --write`: the answers that matter, with contact fields dropped, addresses shown as
    "profile address", self-ID / EEO answers as "self-ID", essays as a word count.

Writers: toolkit/gate.py (every gate run records what it read), cli/answers_sent.py --add (pages the gate cannot see:
Taleo / Phenom / Easy Apply steps whose final page shows no answers). Standard library only; never raises into a
caller (a logging failure must not block a submit).
"""
import datetime
import json
import os
import re
from sensitive_fields import sensitive

PIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(PIPELINE, ".form-log")
BLOCK_HEAD = "Answers sent"

_CONTACT = re.compile(r"\b(first|last|middle|full|legal|preferred)[ _-]?name\b|^name\b|\bname\s*\*?$|e-?mail|phone|mobile|"
                      r"linkedin|github|website|portfolio|\burl\b|twitter|\bx\.com\b", re.I)
_ADDRESS_Q = re.compile(r"address|street|\bzip\b|postal|post ?code|\bapt\b|apartment|suite|county", re.I)
_SELF_ID = re.compile(r"gender|\bsex\b|race|ethnic|hispanic|latin[oa]|veteran|disab|sexual|orientation|transgender|"
                      r"pronoun|lgbt|neurodiver|self[- ]identif|\beeo\b|military", re.I)
_SELF_ID_A = re.compile(r"\b(male|female|man|woman|non-?binary|transgender|asian|white|black|african|caucasian|hispanic|"
                        r"latin[oax]|latine|native (american|hawaiian|alaskan?)|american indian|alaska native|"
                        r"pacific islander|two or more races|veteran|disab\w*|heterosexual|straight|gay|lesbian|"
                        r"bisexual|queer|asexual)\b|self[- ]identif|decline to (answer|state|identify|disclose)|"
                        r"(don'?t|do not) wish to (answer|identify|disclose|self)|prefer not to (say|answer|disclose|identify)",
                        re.I)
_NEVER = re.compile(r"password|passcode|\bssn\b|social security|date of birth|birth ?date|\bdob\b", re.I)
_ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
_EMAIL_A = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_A = re.compile(r"(?<![\d.])(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?![\d.])")


def _path(job_path):
    stem = os.path.splitext(os.path.basename(str(job_path)))[0]
    return os.path.join(LOG_DIR, stem + ".jsonl")


def _address_tokens():
    """Mask the configured street, unit and ZIP even under unfamiliar labels."""
    try:
        import profile as _profile
        addr = _profile.address()
        return {v.lower() for key in ("address1", "address2", "zip")
                if (v := str(addr.get(key) or "").split(",")[0].strip())}
    except Exception:
        return set()


def record(job_path, url, qa, verdict="", source="gate"):
    """Append one run: qa = [{"q", "a", "k"}] as gate.py reads them. Returns the log path, or None on any error."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        row = {"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "source": source,
               "url": str(url or "")[:300], "verdict": verdict,
               "qa": [dict({"q": str(x.get("q", ""))[:700], "a": str(x.get("a", ""))[:4000], "k": x.get("k", "")},
                           **({"n": str(x["n"])[:200]} if x.get("n") else {}))
                      for x in (qa or []) if not sensitive(x) and str(x.get("a", "")).strip()]}
        p = _path(job_path)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return p
    except Exception:
        return None


def entries(job_path):
    try:
        with open(_path(job_path), encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        for row in rows:
            row["qa"] = [x for x in row.get("qa", []) if not sensitive(x)]
        return rows
    except (OSError, ValueError):
        return []


def latest_gate(job_path):
    if not job_path:
        return {}
    return next((r for r in reversed(entries(job_path)) if r.get("source") == "gate"), {})


def passed(job_path, url, loaded):
    """Latest gate run must have passed on this URL since the last navigation."""
    if not job_path or not loaded:
        return False
    last = latest_gate(job_path)
    return bool(last and last["verdict"] == "PASS" and last["url"] == url[:300] and
                datetime.datetime.fromisoformat(last["time"]).timestamp() >= int(loaded / 1000))


def redact(q, a, k="", tokens=None):
    """The line to show in the tracked job file for one answer, or None to leave it out."""
    q = re.sub(r"\s+", " ", str(q or "")).strip()
    a = re.sub(r"\s+", " ", str(a or "")).strip()
    if not a or sensitive({"q": q, "k": k}) or _NEVER.search(q):
        return None
    if _CONTACT.search(q) and not re.search(r"\?|authori|sponsor|located|relocat", q, re.I):
        return None
    if _EMAIL_A.search(a) or _PHONE_A.search(a):   # redact contact information regardless of field length
        return "%s -> contact field (not shown)" % (q if len(q) <= 160 else q[:110] + " ... " + q[-45:])
    shown_q = q if len(q) <= 160 else q[:110] + " ... " + q[-45:]
    tokens = _address_tokens() if tokens is None else tokens
    if _ADDRESS_Q.search(q) or any(t in a.lower() for t in tokens) or (_ZIP.search(a) and len(a) < 40):
        return "%s -> profile address (not shown)" % shown_q
    if _SELF_ID.search(q) or (k != "textarea" and len(a) <= 200 and _SELF_ID_A.search(a)):
        return "%s -> self-ID answer (answers-private.md)" % shown_q
    if k == "textarea" or len(a) > 200:
        return "%s -> free text, %d words (see Essay drafts)" % (shown_q, len(a.split()))
    return "%s -> %s" % (shown_q, a[:150])


def summary(job_path, hours=96):
    """Redacted lines from the runs in the last `hours`, one per question (the latest answer wins), in form order."""
    now = datetime.datetime.now().astimezone()
    seen, order = {}, []
    tokens = _address_tokens()
    for row in entries(job_path):
        try:
            age = (now - datetime.datetime.fromisoformat(row["time"])).total_seconds() / 3600
        except (KeyError, ValueError):
            continue
        if age > hours:
            continue
        names = {}
        for x in row.get("qa", []):
            if str(x.get("k", "")) != "checkbox":
                base = re.sub(r"\W+", " ", str(x.get("q", "")).lower()).strip()[:200] + "|" + str(x.get("k", ""))
                names.setdefault(base, set()).add(str(x.get("n") or ""))
        row_ans, row_q = {}, {}
        for x in row.get("qa", []):
            k = str(x.get("k", ""))
            key = re.sub(r"\W+", " ", str(x.get("q", "")).lower()).strip()[:200] + "|" + k
            if k != "checkbox" and len(names.get(key, ())) > 1:
                key += "|" + str(x.get("n") or "")
            a = str(x.get("a") or "")
            if k == "checkbox" and key in row_ans:
                if a not in row_ans[key].split("; "):
                    row_ans[key] += "; " + a
            else:
                row_ans[key] = a
            row_q[key] = (x.get("q"), k)
        for key, a in row_ans.items():
            line = redact(row_q[key][0], a, row_q[key][1], tokens)
            if line is None:
                continue
            if key not in seen:
                order.append(key)
            seen[key] = line
    return [seen[k] for k in order]


def notes_block(job_path, hours=96):
    """The Notes block for the job file, or "" when nothing was logged."""
    lines = summary(job_path, hours)
    if not lines:
        return ""
    srcs = sorted({r.get("source", "") for r in entries(job_path)})
    return ("%s (%s; full log in pipeline/.form-log/, local only):\n" % (BLOCK_HEAD, " + ".join(srcs))
            + "\n".join("- " + l for l in lines) + "\n")


def write_block(job_path, hours=96):
    """Put (or replace) the Answers sent block in the job file's Notes, before ## Job description. Returns the block."""
    block = notes_block(job_path, hours)
    if not block:
        return ""
    t = open(job_path, encoding="utf-8").read()
    t = re.sub(r"\n%s \([^\n]*\):\n(?:- [^\n]*\n)*" % re.escape(BLOCK_HEAD), "\n", t)
    if "\n## Job description" in t:
        t = t.replace("\n## Job description", "\n" + block + "\n## Job description", 1)
    else:
        t = t.rstrip("\n") + "\n\n" + block
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import jobfiles
    jobfiles.write(job_path, t)
    return block
