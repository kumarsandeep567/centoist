"""Forward Claude's last terminal message to Telegram when the user has not answered it at the desk.

Wired as Claude Code hooks in pipeline/.claude/settings.local.json:

    Stop             python -I -X utf8 toolkit/cli/tg_nudge.py stop     (stdin: the hook JSON)
    UserPromptSubmit python -I -X utf8 toolkit/cli/tg_nudge.py prompt   (the user typed at the desk: cancel)

`stop` records the turn and starts a detached `deliver`, which waits TG_NUDGE_DELAY seconds (default 180) and sends
the turn's final text through tg.py, unless any of these holds:
  - the user typed in the terminal since (UserPromptSubmit),
  - a newer Stop superseded it, or the transcript has user / assistant entries after the stop (Claude is working
    again; system entries such as the away_summary do not count),
  - the turn already ran `tg.py send` (the user got it on Telegram),
  - it is outside the alert hours (settings.json "timezone" and "alert_hours" start/end; default 08:00-22:00 in
    the system's local timezone),
  - the final text is empty.
The full text is sent (redacted).
Only lines that must never leave the machine are replaced with "[in terminal]": street addresses and ZIPs from
the profile address or address-shaped text, verification / one-time codes, SSNs, password values, tokens and API keys,
values from the profile's answers-private.md, and fenced code blocks (where resume text or file dumps usually sit);
email addresses and phone numbers (answers.md data) are masked in place. Posting ids inside http(s) URLs are not read
as phone numbers, ZIPs or codes. A message with anything cut ends with "Some details are in the terminal."
tg.py runs every message it sends through the same redact().

    python -I -X utf8 toolkit/cli/tg_nudge.py test "text"     # redact + send now (no delay, no hour check)
    python -I -X utf8 toolkit/cli/tg_nudge.py redact < FILE   # print what would be sent
State and log live in pipeline/.claude/tg-nudge/ (gitignored with .claude/): state.json (the pending timer) and log.jsonl,
one JSON object per decision: {"ts", "event": stop|prompt|deliver|error, "token", "outcome", "reason", "chars"}.
JSON Lines, not one JSON document, so each hook appends a line without rewriting the file.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import profile as _profile
PY = sys.executable
TG = os.path.join(HERE, "tg.py")
STATE_DIR = os.path.join(PIPE, ".claude", "tg-nudge")
STATE = os.path.join(STATE_DIR, "state.json")
LOG = os.path.join(STATE_DIR, "log.jsonl")
DELAY = int(os.environ.get("TG_NUDGE_DELAY", "180"))
HOURS = (8, 22)                      # default alert hours, [start, end), in the alert timezone
TAIL_BYTES = 3_000_000               # the session transcript runs to hundreds of MB: read only its end
MAX = 3500
CUT = "[in terminal]"


def log(event, outcome, token=None, reason=None, **extra):
    """Append one JSON line: {"ts", "event", "token", "outcome", "reason", ...}. Never raises."""
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "event": event, "token": token,
           "outcome": outcome, "reason": reason}
    rec.update(extra)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def load_state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_state(st):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, STATE)


def alert_hours(cfg=None):
    """(timezone name or '', start hour, end hour) from settings.json alert_hours; '' = the system's local zone."""
    use_profile = cfg is None
    if use_profile:
        cfg = _profile.setting("alert_hours", {})
    cfg = cfg if isinstance(cfg, dict) else {}
    tz = _profile.setting("timezone") if use_profile else None
    tz = tz or cfg.get("timezone")
    tz = tz if isinstance(tz, str) else ""
    hours = []
    for key, default in (("start", HOURS[0]), ("end", HOURS[1])):
        v = cfg.get(key)
        hours.append(v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 24 else default)
    return tz.strip(), hours[0], hours[1]


def _windows_wall_time(tz, aware):
    """Use Windows ICU when Python has no installed IANA database."""
    import ctypes as c

    try:
        icu = c.CDLL("icu.dll")
        icu.ucal_open.restype = c.c_void_p
        status, known = c.c_int(), c.c_int8()
        buf = c.create_unicode_buffer(128)
        icu.ucal_getCanonicalTimeZoneID(tz, -1, buf, len(buf), c.byref(known), c.byref(status))
        if status.value > 0 or not known.value:
            return None  # ICU would otherwise silently use GMT for unknown zones.
        cal = c.c_void_p(icu.ucal_open(buf, -1, b"en", 0, c.byref(status)))
        if not cal:
            return None
        try:
            icu.ucal_setMillis(cal, c.c_double(aware.timestamp() * 1000), c.byref(status))
            # UCAL_ZONE_OFFSET and UCAL_DST_OFFSET are both in milliseconds.
            offset = sum(icu.ucal_get(cal, field, c.byref(status)) for field in (15, 16))
            if status.value <= 0:
                return aware.replace(tzinfo=None) + dt.timedelta(milliseconds=offset)
        finally:
            icu.ucal_close(cal)
    except (AttributeError, OSError):
        return None


def local_now(tz="", utc=None):
    """Wall time in `tz` (an IANA name, or a fixed offset such as 'UTC+01:00'); '' = the system's local zone."""
    utc = utc or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    aware = utc.replace(tzinfo=dt.timezone.utc)
    if not tz:
        return aware.astimezone().replace(tzinfo=None)
    if tz.upper() in ("UTC", "GMT", "ETC/UTC"):
        return utc
    m = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?", tz, re.I)
    if m:
        off = dt.timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        return utc + (off if m.group(1) == "+" else -off)
    try:
        from zoneinfo import ZoneInfo
        return aware.astimezone(ZoneInfo(tz)).replace(tzinfo=None)
    except (KeyError, ValueError):
        if os.name == "nt":
            local = _windows_wall_time(tz, aware)
            if local is not None:
                return local
        log("hours", "error", reason="unknown timezone %r in settings.json; using the local zone" % tz)
        return aware.astimezone().replace(tzinfo=None)


def in_hours(utc=None, cfg=None):
    tz, start, end = alert_hours(cfg)
    h = local_now(tz, utc).hour
    return start <= h < end if start <= end else (h >= start or h < end)


# --- the turn's final text from the transcript --------------------------------------------------------------------
def _tail_entries(path):
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        fh.seek(max(0, size - TAIL_BYTES))
        raw = fh.read().decode("utf-8", "replace")
    lines = raw.splitlines()
    if size > TAIL_BYTES:
        lines = lines[1:]                # first line is cut mid-record
    out = []
    for l in lines:
        try:
            out.append(json.loads(l))
        except Exception:
            continue
    return out


def _is_turn_start(e):
    """A user entry that is not a tool result: a typed prompt or a system notification that woke Claude."""
    if e.get("type") != "user" or e.get("isSidechain"):
        return False
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        return True
    return isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "text" for b in c) and \
        not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)


def _entry_time(e):
    """Epoch seconds of an entry's ISO timestamp; None when it has none; -1 when it cannot be read."""
    s = e.get("timestamp")
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return -1


def active_since(entries, stop_at):
    """True when a user or assistant entry was written after stop_at: a typed prompt, a hook-injected one (task
    notification, peer message), a tool result or Claude's own output all mean the session moved on. Entries of other
    types (system away_summary, queue-operation, mode, ...) do not count. When unsure (a user / assistant entry with
    an unreadable timestamp, or one with none after an entry newer than the stop), it counts: skipping is the safe side."""
    past = False
    for e in entries:
        t = _entry_time(e)
        if t is not None and t > stop_at:
            past = True
        if e.get("type") not in ("user", "assistant"):
            continue
        if t == -1 or (t is None and past) or (t is not None and t > stop_at):
            return True
    return False


SENT_RX = re.compile(r"\btg\.py[\"']?\s+send\b"
                     # these message the user too, so the nudge would be a duplicate
                     r"|\bfrom\s+(?:[\w.]+\.)?tg\s+import\b[^\n]*\bsend\b|\btg\.send\s*\(|\bdigest\.py\b")


def last_turn(entries):
    """(final text, sent_on_telegram) for the last turn: text blocks after the turn's last tool call."""
    start = max((i for i, e in enumerate(entries) if _is_turn_start(e)), default=-1)
    texts, sent = [], False
    for e in entries[start + 1:]:
        if e.get("type") != "assistant" or e.get("isSidechain"):
            continue
        for b in (e.get("message") or {}).get("content") or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                # only a command that ran tg.py send counts (a file written with "tg.py send" in it does not)
                cmd = str((b.get("input") or {}).get("command") or "") if b.get("name") in ("Bash", "PowerShell") else ""
                if SENT_RX.search(cmd):
                    sent = True
                texts = []               # only the text after the last tool call is the reply
            elif b.get("type") == "text" and b.get("text", "").strip():
                texts.append(b["text"])
    return "\n\n".join(texts).strip(), sent


# --- redaction -----------------------------------------------------------------------------------------------------
def _address_values():
    try:
        addr = _profile.address()
    except (OSError, ValueError):
        return []
    return [str(addr[k]) for k in ("address1", "address2", "zip") if addr.get(k)]


# Centoist #10: tokens, API keys and the user's private answers never leave the machine either. An agent that read a
# hostile posting, page or email could be talked into printing one.
SECRET = re.compile(
    r"(?<!\d)\d{6,}:[A-Za-z0-9_-]{30,}"                                                  # Telegram bot token
    r"|(?<![A-Za-z])(?:sk-[A-Za-z0-9_-]{6,}|gh[pousr]_[A-Za-z0-9]{6,}|github_pat_\w{20,}|xox[a-z]*-[A-Za-z0-9-]{6,}"
    r"|AKIA[0-9A-Z]{12,}|AIza[A-Za-z0-9_-]{30,})")
# "API_KEY=...", "token: ...", "Bearer ...": the value needs a letter and a digit, so a numeric "?token=" posting id stays
CREDENTIAL = re.compile(
    r"(?:(?:api[_-]?key|token|secret)\s*(?:[:=]|\bis\b)\s*|\bbearer\s+)['\"]?"
    r"(?=[A-Za-z0-9+/_.-]*[A-Za-z])(?=[A-Za-z0-9+/_.-]*\d)[A-Za-z0-9+/_.-]{12,}", re.I)
URL_CODE = re.compile(r"[?&#](?:code|otp|passcode|pin|verification_?code)=(?=[^&#\s]{4})[^&#\s]*\d", re.I)
_URL = re.compile(r"(https?://\S+)", re.I)
# NAME_SECRET=..., aws_secret_access_key: ... (the value is only looked at, so a second name on the line is seen too)
_ASSIGN = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)['\"]?\s*([=:])\s*['\"]?(?=([^\s'\"]{1,200}))")
_UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.I)
_LONG = re.compile(r"[A-Za-z0-9+_-]{32,}")
# a CamelCase name, digits only after a word: SoftwareEngineer, ResumeDraft2026, MLOps
# Two-letter words are listed: any capital + small letter would let many more random tokens through
_CAMEL = (r"[a-z]*(?:(?:[A-Z][a-z]{2,}|[A-Z]{2,}(?![A-Za-z])|[A-Z]+(?=[A-Z][a-z]{2,})"
          r"|(?:Of|To|In|On|At|By|An|Or|My|Is|No|Mc|Ml|Ai|Qa|Ux|Ui|Js|Go|Db|Id)(?![a-z0-9]))\d{0,4})*\d{0,4}")
_NAME = re.compile(_CAMEL)
# one part of an ordinary file or branch name: hex, capitals, a short tag (SDE2, L4, v2, t3, 10x) or a name
_WORD = re.compile(r"[a-f0-9]+|[A-Z]+|[A-Za-z]{1,4}\d{1,4}[a-z]?|\d{1,4}[A-Za-z]{1,3}|" + _CAMEL)
_GIT_SHA = re.compile(r"[0-9a-f]{40}")
_AS_IS = re.compile(r"(https?://\S+|(?<![0-9A-Za-z])[0-9a-f]{40}(?![0-9A-Za-z]))", re.I)   # not read for phones / ZIPs
# answers-private.md entries that are not answers: labels, "a / b" or "a, b" option lists
_LABEL_OR_OPTIONS = re.compile(
    r"[:?]$|^[\s:-]+$|^(?:date of birth|full name|first name|last name|street address|phone number|"
    r"email address|prefer not to (?:say|answer|disclose)|not applicable|select (?:one|all))$"
    r"|[a-z]\s*/\s*[a-z]|\s+or\s+|^[a-z]+(?:[,;]\s*[a-z]+)+$", re.I)


def _private_values():
    """Values in the profile's answers-private.md, read at redaction time: "- Field: value" lines, table rows and bare
    lines. Short answers, single words, labels, option lists and <placeholders> also occur in everyday updates, so they
    are not matched."""
    try:
        with open(_profile.ANSWERS_PRIVATE, encoding="utf-8-sig", errors="replace") as fh:
            text = fh.read()
    except FileNotFoundError:
        return []
    values = set()
    for line in re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^[-*+]\s+", "", line).replace("**", "")
        fields = line.strip("|").split("|")[1:] if line.startswith("|") else re.split(r"\s*[:=]\s*", line, maxsplit=1)[-1:]
        for field in fields:
            value = field.strip(" \t`\"'")
            if value.startswith("<") and value.endswith(">"):
                continue
            if len(value) >= 6 and not value.isalpha() and not _LABEL_OR_OPTIONS.search(value):
                values.add(value)
    return sorted(values)


def _env_secret(line):
    """NAME_PASSWORD=x (after ":" a plain word is a status, as in "DB_PASSWORD: missing"), or NAME_SECRET / NAME_TOKEN /
    NAME_KEY with a value that has letters and digits, outside URLs. A lower-case "key" name counts only as private /
    access / api key, so "sort_key" and "dedup_key" stay."""
    urls = [m.span() for m in _URL.finditer(line)]
    for m in _ASSIGN.finditer(line):
        name, sep, value = m.groups()
        words = set(name.lower().split("_"))
        if value[0] in "<[" or any(a <= m.start() < b for a, b in urls):         # a <placeholder>, or a query string
            continue
        if words & {"password", "passwd", "pwd"}:
            if re.search(r"\w", value) and (sep == "=" or not value.strip(".,;:()!?").isalpha()):
                return True
        elif words & {"secret", "token"} or ("key" in words and (name.isupper() or words & {"private", "access", "api"})):
            if len(value) >= 8 and value[0] != "$" and re.search("[A-Za-z]", value) and re.search("[0-9]", value):
                return True
    return False


def _unemphasized(line):
    """The line without Markdown emphasis and code marks, for the rules only: "*Password:* x" reads "Password: x". An
    underscore inside a name stays."""
    return re.sub(r"[*`~]+|\|\||(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])", "", line)


def _has_secret(line):
    """A token or key on the line. Explicit shapes count anywhere, URLs included; a long random-looking run counts only
    outside URLs and UUIDs (those usually name a posting), and a git commit SHA or a long file name is not one."""
    if SECRET.search(line) or CREDENTIAL.search(line) or URL_CODE.search(line) or _env_secret(line):
        return True
    for token in _LONG.findall(_UUID.sub(" ", _URL.sub(" ", line))):
        if (re.fullmatch(r"[A-Za-z0-9+]{40,}", token) and not _GIT_SHA.fullmatch(token)
                and not (re.search("[A-Z]", token) and _NAME.fullmatch(token))):
            return True
        if (re.search("[A-Z]", token) and re.search("[a-z]", token) and re.search("[0-9]", token)
                and not all(_WORD.fullmatch(p) for p in re.split("[-_]+", token) if p)):
            return True
    return False


SUFFIX = (r"(?:St|Street|Ave|Avenue|Rd|Road|Way|Blvd|Boulevard|Dr|Drive|Ln|Lane|Ct|Court|Pl|Place|Pkwy|Parkway|Ter|Terr"
          r"|Terrace|Cir|Circle|Hwy|Highway|Sq|Square|Trl|Trail|Aly|Alley|Plz|Plaza|Cres|Crescent|Pike|Mews)")
# the code keyword may sit on the line before the code, and a code may be split "123 456"
CODE_KW = r"\b(?:code|otp|passcode|verification|pin)\b"
CODE_TOKEN = r"(?:\b(?=[A-Z0-9-]{4,10}\b)(?=[^\s]*\d)[A-Z0-9-]{4,10}\b|(?<!\d)\d{3}[\s-]\d{3}(?!\d))"
CODE_TURN = re.compile(r"\b(?:code|codes|otp|passcode|verification|verify|verified)\b", re.I)
CODE_DIGITS = re.compile(r"(?<![\w/.#:+-])\d{6,8}(?![\w/-]|\.\d)")     # a standalone 6-8 digit token
# a value after "password:" / "=" / "is", or a quoted one; plain "type the password..." stays. Checked with URLs in place
PASSWORD = re.compile(r"\b(?:password|passwd|pwd|pw)\b\s*(?:[:=]|\bis\b)\s*(?=\S*\w)\S+|\b(?:password|passwd|pwd|pw)\b\W{0,3}[`'\"][^`'\"\s]+[`'\"]", re.I)
LINE_RULES = [
    re.compile(r"\b\d{1,6}\s+(?:[A-Z0-9][\w.'-]*\s+){1,4}" + SUFFIX + r"\b\.?", re.I),   # street address
    re.compile(r"\b(?:apt|apartment|suite|ste|unit|bldg)\b\.?\s*#?\s*\d+[A-Z]?\b", re.I),  # unit
    re.compile(CODE_KW + r"[^\n]{0,40}?" + CODE_TOKEN, re.I),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),                                               # SSN
    re.compile(r"^(?=.*\b(?:ssn|social)\b).*(?<!\d)\d{3}[-\s]?\d{2}[-\s]?\d{4}(?!\d)", re.I),   # SSN, no dashes
    PASSWORD,
]
JOIN_RULES = [r for r in LINE_RULES if r.pattern.find(CODE_KW) != 0]   # all but the code rule
CODE_NEXT = re.compile(r"^[\s*_>`#:.-]*(?!\d{4}-\d{2}-\d{2}\b)" + CODE_TOKEN, re.I)   # starts with a code; a date is not one
_ST = ("AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH"
       "|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|PR")
_STATES = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho"
           "|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota"
           "|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York"
           "|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota"
           "|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|Puerto Rico"
           "|District of Columbia")
ZIP5 = r"\d{5}(?:-\d{4})?(?!\d)"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
INLINE = [
    (re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"), "[phone]"),
    # a ZIP after a state code or name in any case ("Springfield IL, 62704"), or after zip / postal
    (re.compile(r"(\b(?:" + _ST + "|" + _STATES + r")\b\.?,?\s*)(?<!\d)" + ZIP5, re.I), r"\1[ZIP]"),
    (re.compile(r"(\b(?:zip|postal|postcode)\b[^\d\n]{0,20})(?<!\d)" + ZIP5, re.I), r"\1[ZIP]"),
]


def _address_patterns():
    """Regexes for the profile address values, as (street, zips). street: each value verbatim (any whitespace, line
    breaks included), plus the house number and first street word of a street line (e.g. "123 Oak Street" or a line
    break after the name). zips: a numeric postal code and the 5-digit part of a ZIP+4, never inside a longer number or
    word (a posting id, a commit SHA) or a requisition number (R-2026-..., R-, JR-, REQ-)."""
    vals = sorted(_address_values(), key=len, reverse=True)
    whole, parts, zips = [], [], []              # whole values first, so a part never splits one ("62704" of a ZIP+4)
    for v in vals:
        if re.fullmatch(r"\d{4,6}(?:-\d{4})?", v.strip()):
            for code in dict.fromkeys((v.strip(), v.strip().split("-")[0])):
                zips.append(r"(?<![A-Za-z0-9])(?<!\d-)(?<!\bR-)(?<!JR-)(?<!REQ-)%s(?![A-Za-z0-9])" % code)
            continue
        whole.append(re.escape(v).replace(r"\ ", r"\s+"))
        m = re.match(r"(\d{1,6})\s+([A-Za-z][\w'-]*)", v)
        if m:
            parts.append(r"\b%s\s+%s\b" % (m.group(1), re.escape(m.group(2))))
    return whole + parts, zips


def _crosses(line, nxt):
    """A JOIN_RULES match on the two lines joined that starts in `line` and ends in `nxt` (one rule broken over the
    line break), not a match that sits wholly in `nxt` (that line is cut on its own)."""
    joined = line + " " + nxt
    return any(m.start() < len(line) and m.end() > len(line) + 1 for r in JOIN_RULES for m in r.finditer(joined))


def redact(text, *, limit=MAX):
    """(text to send, anything_cut). limit=None keeps the whole text (tg.py splits long messages itself)."""
    cut = False
    out = re.sub(r"```.*?```", lambda m: CUT, text, flags=re.S)
    out = re.sub(r"~~~.*?~~~", lambda m: CUT, out, flags=re.S)            # tilde fences
    out = re.sub(r"(?:```|~~~).*\Z", lambda m: CUT, out, flags=re.S)      # an unclosed fence, to the end
    cut |= out != text
    # Telegram gets plain text. Drop **bold** before the rules run, so "**Password:** x" cannot slip past them
    out = re.sub(r"\*\*(.+?)\*\*", r"\1", out)
    street, zips = _address_patterns()
    for p in street:
        new = re.sub(p, CUT, out, flags=re.I)
        cut |= new != out
        out = new
    parts = _URL.split(out)                      # like the other digit rules, a postal code is not read inside a URL
    for j in range(0, len(parts), 2):
        for p in zips:
            parts[j] = re.sub(p, CUT, parts[j], flags=re.I)
    cut |= "".join(parts) != out
    out = "".join(parts)
    raw = out.splitlines()
    # posting ids in a URL look like phone numbers and codes: the line rules read each URL as "[link]", while secrets,
    # passwords and private values are checked against the line as written
    src = [_URL.sub("[link]", line) for line in raw]
    bare = [_unemphasized(line) for line in src]
    code_turn = bool(CODE_TURN.search("\n".join(bare)))
    private = [re.compile(r"(?<!\w)" + re.escape(v).replace(r"\ ", r"\s+") + r"(?!\w)", re.I) for v in _private_values()]
    drop = set()
    prev = ""                                    # the previous non-blank line
    for i, line in enumerate(src):
        if any(_has_secret(t) or PASSWORD.search(t) or any(rx.search(t) for rx in private)
               for t in (raw[i].replace("`", ""), _unemphasized(raw[i]))):
            drop.add(i)
        seen = (line, bare[i])                   # as written, and without emphasis marks
        if any(r.search(t) for r in LINE_RULES for t in seen):
            drop.add(i)
        elif i + 1 < len(src) and src[i + 1].strip() and (_crosses(line, src[i + 1]) or _crosses(bare[i], bare[i + 1])):
            drop.update((i, i + 1))              # an address (or SSN, password) broken over two lines
        elif re.search(CODE_KW, prev, re.I) and any(CODE_NEXT.search(t) for t in seen):
            drop.add(i)                          # "the code:" then the code on its own line
        elif code_turn and any(CODE_DIGITS.search(t) for t in seen):
            drop.add(i)                          # a bare 6-8 digit number in a turn about codes
        if line.strip():
            prev = bare[i]
    lines = []
    for i, line in enumerate(raw):
        if i in drop:
            lead = re.match(r"\s*(?:[-*](?=\s)|\d+\.)?\s*", line).group(0)    # a "- " bullet, not "**bold"
            lines.append(lead + CUT); cut = True
            continue
        parts = _AS_IS.split(EMAIL.sub("[email]", line))
        for j in range(0, len(parts), 2):        # odd entries are the captured URLs and commit SHAs
            for rx, rep in INLINE:
                parts[j] = rx.sub(rep, parts[j])
        new = "".join(parts)
        cut |= new != line
        lines.append(new)
    out = "\n".join(lines)
    out = re.sub(r"`([^`\n]+)`", r"\1", out)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    if limit and len(out) > limit:
        out = out[:limit].rsplit("\n", 1)[0] + "\n\n(cut short; the rest is in the terminal)"
    return out, cut


def compose(text):
    body, cut = redact(text)
    msg = "From the terminal (waiting on you):\n\n" + body
    if cut:
        msg += "\n\nSome details are in the terminal."
    return msg


def send(msg):
    fd, path = tempfile.mkstemp(prefix="tg-nudge-", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(msg)
    try:
        r = subprocess.run([PY, "-I", "-X", "utf8", TG, "send", "--body", path], cwd=PIPE,
                           capture_output=True, text=True, timeout=60)
        return (r.stdout + r.stderr).strip()
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


# --- hook modes ------------------------------------------------------------------------------------------------------
def _hook_input():
    try:
        return json.loads(sys.stdin.read() or "{}")
    except Exception:
        return {}


def on_stop():
    h = _hook_input()
    if h.get("stop_hook_active"):
        return
    tr = h.get("transcript_path") or ""
    st = load_state()
    token = "%d-%d" % (time.time() * 1000, os.getpid())
    st.update({"token": token, "stop_at": time.time(), "transcript": tr, "session": h.get("session_id"),
               "last_message": h.get("last_assistant_message")})
    save_state(st)
    flags = 0
    if os.name == "nt":
        flags = 0x00000200 | 0x08000000        # CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    args = [PY, "-I", "-X", "utf8", os.path.abspath(__file__), "deliver", token]
    kw = dict(cwd=PIPE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              close_fds=True)
    try:
        subprocess.Popen(args, creationflags=flags | 0x01000000, **kw)    # + CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(args, creationflags=flags, **kw)                 # the job object forbids breakaway
    log("stop", "queued", token, delay=DELAY)


def on_prompt():
    _hook_input()
    st = load_state()
    st["prompt_at"] = time.time()
    st["token"] = None
    save_state(st)
    log("prompt", "cancelled", reason="a new prompt (typed at the terminal, or a notification turn)")


def deliver(token):
    time.sleep(DELAY)
    st = load_state()
    if st.get("token") != token:
        return log("deliver", "skipped", token, "superseded or cancelled")
    if (st.get("prompt_at") or 0) > (st.get("stop_at") or 0):
        return log("deliver", "skipped", token, "new prompt since the stop")
    if not in_hours():
        tz, start, end = alert_hours()
        return log("deliver", "skipped", token, "outside %02d-%02d %s" % (start, end, tz or "local time"))
    tr = st.get("transcript") or ""
    text, sent = "", False
    if tr and os.path.exists(tr):
        entries = _tail_entries(tr)
        # check user / assistant entries rather than file mtime (away_summary updates mtime without real work)
        if active_since(entries, st.get("stop_at") or 0):
            return log("deliver", "skipped", token, "new user/assistant entries since the stop (Claude is working again)")
        text, sent = last_turn(entries)
    if sent:
        return log("deliver", "skipped", token, "turn already messaged Telegram")
    text = text or (st.get("last_message") or "").strip()
    if not text:
        return log("deliver", "skipped", token, "no final text")
    r = send(compose(text))
    st = load_state()
    if st.get("token") == token:
        st["token"] = None
        save_state(st)
    log("deliver", "sent" if "sent" in r else "send failed", token, r[:120], chars=len(text))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if mode == "stop":
            on_stop()
        elif mode == "prompt":
            on_prompt()
        elif mode == "deliver":
            deliver(sys.argv[2])
        elif mode == "redact":
            print(compose(sys.stdin.read()))
        elif mode == "test":
            print(send(compose(" ".join(sys.argv[2:]) or "tg_nudge test message")))
        else:
            print(__doc__)
    except Exception as ex:                  # a hook must never break the session
        log(mode or "?", "error", reason=repr(ex)[:300])


if __name__ == "__main__":
    main()
