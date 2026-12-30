"""Two-way Telegram chat between the user's phone and this Claude Code session. No browser.

Talks to the user's bot through the Telegram Bot API directly:

    python -I -X utf8 toolkit/cli/tg.py send "Example Corp: on the review page" [--title T] [--quiet] [--file PATH]...
        [--action "Open posting=URL"]          # sends to every allowlisted chat
    python -I -X utf8 toolkit/cli/tg.py send --body MSG.txt
    python -I -X utf8 toolkit/cli/tg.py wait [--max-wait SECONDS]   # blocks until the user texts, prints, exits 0
    python -I -X utf8 toolkit/cli/tg.py inbox                      # prints anything waiting, never blocks
    python -I -X utf8 toolkit/cli/tg.py typing                     # "typing..." in the chat for ~5 s
    python -I -X utf8 toolkit/cli/tg.py --test

Claude runs `wait` as a background task: it exits on the user's message, which re-invokes Claude; Claude answers with
`send` and starts `wait` again. Messages sent while no `wait` runs stay on Telegram's side (24 h) and come out on the
next `wait` / `inbox`. Only senders on the allowlist are read; everything else is confirmed and dropped unread.

Config comes only from the environment or pipeline/.env. Set TELEGRAM_BOT_TOKEN and
TELEGRAM_ALLOW_FROM (comma-separated Telegram user IDs). Only one program may poll a bot at a time.
The wait and inbox commands hold an
OS file lock (.tg-inbox/listener.lock) while they poll, so a second one exits at once with code 3 and names the holder.
The OS drops the lock when the holder dies, killed
by the low-memory reaper included, so there is never a stale lock to clear.

Message content rules: detailed text (company, role, what to do), never answers.md content, resume
text, passwords, codes or other personal data. Every message sent also goes through tg_nudge.redact(), and --file and
--body take only a file under the temp / scratchpad folder: no dotfile, private profile file or anything in this repo.
Photos the user sends are saved under pipeline/.tg-inbox/
(gitignored) and their path printed. Importable: `from tg import send`.
"""
import argparse
import http.client
import json
import mimetypes
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tg_nudge  # noqa: E402
_profile = tg_nudge._profile

PIPE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE = os.path.join(PIPE, ".tg-state.json")
INBOX = os.path.join(PIPE, ".tg-inbox")
# Every allowlisted message is appended here BEFORE the update offset is saved (which tells Telegram it was read),
# with printed=false until `wait` / `inbox` has printed it. A listener killed in between
# leaves it unprinted, and the next `wait` prints it first.
LOG = os.path.join(INBOX, "messages.jsonl")
LOCK = os.path.join(INBOX, "listener.lock")
LOCK_BYTE = 4096  # lock a byte past the holder line, so others can still read who holds it (Windows locks block reads)
API ="https://api.telegram.org"
MAX_CHARS = 4000  # Telegram's limit is 4096 per message


def _dotenv(path):
    out = {}
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return out


def config():
    defaults = _dotenv(os.path.join(PIPE, ".env"))
    cfg = {k: os.environ.get(k, defaults.get(k, "")) for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOW_FROM")}
    allow = [x.strip() for x in cfg.get("TELEGRAM_ALLOW_FROM", "").split(",") if x.strip()]
    cfg["allow"] = allow
    if not cfg.get("TELEGRAM_BOT_TOKEN"):
        raise SystemExit("tg: TELEGRAM_BOT_TOKEN not set (environment or pipeline/.env)")
    # a token with whitespace or an inline "# comment" makes urllib raise InvalidURL with '/bot<token>' in its message;
    # refuse it here without echoing it
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", cfg["TELEGRAM_BOT_TOKEN"]):
        raise SystemExit("tg: TELEGRAM_BOT_TOKEN is malformed (whitespace, quotes or an inline comment?); not printed")
    if not allow:
        raise SystemExit("tg: no allowlisted Telegram user ids (set TELEGRAM_ALLOW_FROM)")
    return cfg


class TgError(Exception):
    pass


def _call(cfg, method, params=None, files=None, timeout=30):
    """POST one Bot API method; returns `result`. Errors never include the token (it is in the url)."""
    url = f"{API}/bot{cfg['TELEGRAM_BOT_TOKEN']}/{method}"
    if files:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (params or {}).items():
            v = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, path in files.items():
            name = os.path.basename(path)
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                         f"Content-Type: {ctype}\r\n\r\n".encode() + open(path, "rb").read() + b"\r\n")
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    else:
        data = json.dumps(params or {}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers={**headers, "User-Agent": "centoist-tg"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            desc = json.loads(e.read().decode("utf-8", "replace")).get("description", "")
        except ValueError:
            desc = ""
        hint = {401: "token rejected (revoked? update TELEGRAM_BOT_TOKEN)",
                409: "another program is polling this bot",
                429: "rate limited"}.get(e.code, "")
        raise TgError(f"HTTP {e.code} {hint} {desc}".strip()) from None
    except urllib.error.URLError as e:
        raise TgError(f"network error {e.reason}") from None
    except TimeoutError:
        raise TgError("timed out") from None
    # anything else (InvalidURL carries the url, so the token; RemoteDisconnected / ConnectionResetError /
    # IncompleteRead during long polls): report the class name only, never the message
    except (http.client.HTTPException, ConnectionError, ValueError, OSError) as e:
        raise TgError(f"connection dropped {type(e).__name__}") from None
    if not body.get("ok"):
        raise TgError(body.get("description", "not ok"))
    return body["result"]


def _chunks(text, n=MAX_CHARS):
    out = []
    while len(text) > n:
        cut = text.rfind("\n", 0, n)
        cut = cut if cut > n // 2 else n
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return out + [text] if text else out


# Centoist #10: an agent that read a hostile posting, page or email can be talked into attaching a private file
_PRIVATE_NAME = re.compile(r"answers.*\.md|form-answers\.json.*|consents\.json|submit-approvals\.json.*|address-book.*|"
                           r"references(\.md)?|.*\.env|id_(rsa|dsa|ecdsa|ed25519).*|.*\.(pem|key|p12|pfx|ppk)|"
                           r".*(token|secret|credential|api[_-]?key).*", re.I)


def _send_path(name):
    """The resolved path of a file that may leave the machine: a regular file (one link only) under the temp folder, where
    the session scratchpad lives, with no dot-named or private part, outside this repo and the profile."""
    path = Path(name)
    try:
        if str(path).startswith(("\\\\", "//")) or (os.name == "nt" and ":" in str(path)[len(path.drive):]):
            raise ValueError("remote path or file stream")
        real = path.resolve(strict=True)                                   # a link is judged by what it points to
        temp = Path(tempfile.gettempdir()).resolve()
        if (real.is_file() and real.stat().st_nlink == 1 and real.is_relative_to(temp)
                and not any(real.is_relative_to(d) for d in (_profile.ROOT.resolve(), _profile.PROFILE))
                and not any(part.startswith(".") or _PRIVATE_NAME.fullmatch(part.rstrip(" ."))
                            for part in real.relative_to(temp).parts)):
            return str(real)
    except (OSError, RuntimeError, ValueError):
        pass
    raise TgError(f"refusing {path.name!r}: send only a file from the scratchpad / temp folder, never a dotfile or a "
                  "private file")


# a button url: https only, a host, no whitespace or control characters
HTTPS_URL = re.compile(r"https://[^\s\x00-\x1f\x7f-\x9f/?#][^\s\x00-\x1f\x7f-\x9f]*", re.I)


def _safe_url(url):
    """True for an https url that carries nothing redact() would cut; any other button or click url is dropped."""
    return bool(HTTPS_URL.fullmatch(url or "")) and tg_nudge.redact(url, limit=None) == (url, False)


def send(message, title=None, priority="default", tags=None, click=None, actions=None, dry=False, files=None,
         quiet=None):
    """Send one message to every allowlisted chat. notify.send-compatible signature (tags ignored; `click` becomes
    an "Open" button; priority low/min sends silently). Returns True when every chat got it."""
    files = [_send_path(p) for p in files or []]     # refused before anything is sent
    cfg = config()
    text = (f"{title}\n\n{message}" if title else message or "").strip()
    text = tg_nudge.redact(text, limit=None)[0]
    buttons = [(tg_nudge.redact(l, limit=None)[0], u) for l, u in (actions or []) if _safe_url(u)][:3]
    if click and _safe_url(click) and not any(u == click for _, u in buttons):
        buttons.insert(0, ("Open", click))
    markup = {"inline_keyboard": [[{"text": l[:40], "url": u}] for l, u in buttons]} if buttons else None
    silent = quiet if quiet is not None else str(priority).lower() in ("min", "low", "1", "2")
    if dry:
        print("dry run, would send to", len(cfg["allow"]), "chat(s):", json.dumps(
            {"text": text, "buttons": buttons, "silent": silent, "files": files or []}, ensure_ascii=False))
        return True
    ok = True
    for chat in cfg["allow"]:
        try:
            parts = _chunks(text)
            for i, part in enumerate(parts):
                p = {"chat_id": chat, "text": part, "disable_web_page_preview": True, "disable_notification": silent}
                if markup and i == len(parts) - 1:
                    p["reply_markup"] = markup
                _call(cfg, "sendMessage", p)
            for path in files or []:
                kind = "photo" if mimetypes.guess_type(path)[0] in ("image/png", "image/jpeg") else "document"
                _call(cfg, "send" + kind.capitalize(), {"chat_id": chat, "disable_notification": silent},
                      files={kind: path}, timeout=120)
        except TgError as e:
            print(f"tg: send failed: {e}", file=sys.stderr)
            ok = False
    if ok:
        print("tg: sent")
    return ok


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _save_state(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, STATE)


def _download(cfg, file_id, stem):
    info = _call(cfg, "getFile", {"file_id": file_id})
    os.makedirs(INBOX, exist_ok=True)
    path = os.path.join(INBOX, stem + os.path.splitext(info.get("file_path", ""))[1])
    url = f"{API}/file/bot{cfg['TELEGRAM_BOT_TOKEN']}/{info['file_path']}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
            f.write(r.read())
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, ConnectionError, ValueError, OSError):
        raise TgError("file download failed") from None
    return path


def _log_read():
    try:
        with open(LOG, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def _log_append(items):
    os.makedirs(INBOX, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(dict(it, printed=False)) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _log_mark_printed(items):
    ids = {(it["chat_id"], it["message_id"], it["edited"]) for it in items}
    rows = _log_read()
    for r in rows:
        if (r["chat_id"], r["message_id"], r["edited"]) in ids:
            r["printed"] = True
    tmp = LOG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows[-500:]))
    os.replace(tmp, LOG)


def unprinted():
    """Messages a killed listener read from Telegram but never printed."""
    return [{k: v for k, v in r.items() if k != "printed"} for r in _log_read() if not r.get("printed")]


def poll(block_seconds=0):
    """One getUpdates round. Logs the allowlisted messages, then confirms everything it read; returns the messages."""
    cfg = config()
    st = _state()
    params = {"timeout": block_seconds, "allowed_updates": ["message", "edited_message"]}
    if st.get("offset"):
        params["offset"] = st["offset"]
    ups = _call(cfg, "getUpdates", params, timeout=block_seconds + 20)
    out = []
    for u in ups:
        st["offset"] = u["update_id"] + 1
        m = u.get("message") or u.get("edited_message")
        if not m or str((m.get("from") or {}).get("id")) not in cfg["allow"]:
            continue
        item = {"chat_id": m["chat"]["id"], "message_id": m["message_id"], "edited": "edited_message" in u,
                "ts": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m.get("date", 0))),
                "text": m.get("text") or m.get("caption") or ""}
        try:
            if m.get("photo"):
                item["file"] = _download(cfg, m["photo"][-1]["file_id"], f"{m['message_id']}-photo")
            elif m.get("document"):
                item["file"] = _download(cfg, m["document"]["file_id"], f"{m['message_id']}-doc")
            elif m.get("voice"):
                item["text"] = item["text"] or "[voice note: not readable here, ask for text]"
        except TgError as e:
            item["text"] += f" [attachment not saved: {e}]"
        out.append(item)
    if out:
        _log_append(out)   # durable before Telegram is told the updates were read
    if ups:
        _save_state(st)
    return out


def _print(items):
    for it in items:
        tag = " (edited)" if it["edited"] else ""
        print(f"TG {it['ts']} msg {it['message_id']}{tag}: {it['text']}" + (f"\n  file: {it['file']}" if it.get("file") else ""))
    sys.stdout.flush()
    if items:
        _log_mark_printed(items)


def listener_lock():
    """Take the one-listener lock for this process's lifetime. Returns (handle, None), or (None, holder line) when
    another `wait` / `inbox` holds it. Keep the handle open: closing it (or the process dying) releases the lock."""
    os.makedirs(INBOX, exist_ok=True)
    f = open(LOCK, "a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(LOCK_BYTE)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        try:
            # unbuffered and short: a buffered read takes 8 KB, overlaps LOCK_BYTE, and Windows refuses it
            with open(LOCK, "rb", buffering=0) as r:
                holder = (r.read(200).decode("utf-8", "replace").splitlines() or ["unknown"])[0].strip() or "unknown"
        except OSError:
            holder = "unknown"
        return None, holder
    f.seek(0)
    f.truncate()
    f.write(f"pid {os.getpid()} since {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.flush()
    return f, None


def wait(max_wait=0):
    """Block until an allowlisted message arrives (or max_wait seconds pass); print it and return 0 (2 on timeout)."""
    start = time.time()
    backoff = 5
    missed = unprinted()
    if missed:
        print(f"tg: {len(missed)} message(s) read by an earlier listener that stopped before printing them:")
        _print(missed)
        return 0
    while True:
        left = max_wait - (time.time() - start) if max_wait else 50
        if max_wait and left <= 0:
            print("tg: no message within", max_wait, "s")
            return 2
        try:
            items = poll(block_seconds=int(min(50, max(1, left))))
            backoff = 5
        except TgError as e:
            print(f"tg: {e}; retrying in {backoff}s", file=sys.stderr)
            if "HTTP 401" in str(e):
                return 1
            time.sleep(backoff)
            backoff = 5 if "HTTP 409" in str(e) else min(backoff * 2, 120)
            continue
        if items:
            try:
                _call(config(), "sendChatAction", {"chat_id": items[-1]["chat_id"], "action": "typing"})
            except TgError:
                pass
            _print(items)
            return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["send", "wait", "inbox", "typing"])
    ap.add_argument("message", nargs="?")
    ap.add_argument("--body", help="read the message text from this file")
    ap.add_argument("--title")
    ap.add_argument("--file", action="append", default=[], help="attach a file (png/jpg go as photos)")
    ap.add_argument("--action", action="append", default=[], help='"Label=URL" button (up to 3)')
    ap.add_argument("--quiet", action="store_true", help="deliver without a sound")
    ap.add_argument("--max-wait", type=int, default=0, help="wait: give up after N seconds (0 = never)")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    try:
        if a.test:
            sys.exit(0 if send("Test from the job pipeline. Reply here and Claude will see it.", title="Job pipeline")
                     else 1)
        if a.cmd in ("wait", "inbox"):
            _lock, holder = listener_lock()
            if not _lock:
                print(f"tg: a listener is already running ({holder}); not starting a second one "
                      "(two pollers make Telegram answer 409 and fight over updates)")
                sys.exit(3)
        if a.cmd == "wait":
            sys.exit(wait(a.max_wait))
        if a.cmd == "inbox":
            items = poll(0)
            _print(items) if items else print("tg: inbox empty")
            sys.exit(0)
        if a.cmd == "typing":
            cfg = config()
            for chat in cfg["allow"]:
                _call(cfg, "sendChatAction", {"chat_id": chat, "action": "typing"})
            sys.exit(0)
        if a.cmd == "send":
            msg = Path(_send_path(a.body)).read_text(encoding="utf-8").strip() if a.body else a.message
            if not msg and not a.file:
                ap.error("send needs a message, --body or --file")
            acts = [tuple(x.split("=", 1)) for x in a.action if "=" in x]
            sys.exit(0 if send(msg or "", title=a.title, actions=acts, files=a.file, quiet=a.quiet or None,
                               dry=a.dry) else 1)
        ap.error("give a command: send | wait | inbox | typing (or --test)")
    except TgError as e:
        print(f"tg: {e}", file=sys.stderr)
        sys.exit(1)
