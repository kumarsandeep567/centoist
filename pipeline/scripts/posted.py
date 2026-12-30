"""Posting timestamps for job files.

Sets `posted:` to a full ISO timestamp and `posted_raw:` to where it came from.
Sources, best first:
  1. ATS API publish time (exact): Greenhouse first_published, Ashby publishedAt, Lever createdAt.
     This is the original publish time; LinkedIn often shows reposts of old postings as new, so when both
     exist `posted` is the ATS time and the LinkedIn label is appended to `posted_raw`.
  2. LinkedIn card / job-page age label ("Posted 5 hours ago", "1 day ago") minus the time it was read.
     Day/week labels are approximate; the raw label is kept so that is visible.
     Search cards say "Posted N ago" even for reposts; only the job page says "Reposted N ago". A repost
     with no ATS time has an unknown original date: `posted` is left blank (fill order treats it as
     older than a week) and `posted_raw` keeps the label.

Usage:
  python -I -X utf8 scripts/posted.py backfill [--cards FILE ...] [--write]
      FILE is a JSON map {linkedin_job_id: {"lines": [...], "head": "...", "seen_at": iso?}}; when an entry
      has no seen_at, the file's mtime is used as the read time. Pass both cards.json and jds.json (from
      linkedin.fetch_jds, whose "head" holds the job page's Posted / Reposted label).
Library:
  from_label(text, seen_at) -> (iso, raw) | None
  from_ats(url) -> (iso, raw) | None
"""
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.parse
import urllib.request

JOBS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jobs")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "toolkit"))
import jobfiles  # noqa: E402
AGE = re.compile(r"(?:Re)?[Pp]osted (\d+) (minute|hour|day|week|month)s? ago|\b(\d+) (minute|hour|day|week|month)s? ago")
REPOST = re.compile(r"Reposted (\d+) (minute|hour|day|week|month)s? ago")
UNIT = {"minute": dt.timedelta(minutes=1), "hour": dt.timedelta(hours=1), "day": dt.timedelta(days=1),
        "week": dt.timedelta(weeks=1), "month": dt.timedelta(days=30)}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=20))


def _iso(t):
    return t.astimezone().isoformat(timespec="seconds")


def from_label(text, seen_at):
    """Age label in `text`, measured back from `seen_at` (aware datetime). A "Reposted" label wins."""
    m = REPOST.search(text or "") or AGE.search(text or "")
    if not m:
        return None
    n, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    t = seen_at - int(n) * UNIT[unit]
    approx = "" if unit in ("minute", "hour") else " (approximate)"
    return _iso(t), 'LinkedIn "%s" read %s%s' % (m.group(0), _iso(seen_at), approx)


def from_ats(url):
    """Exact publish time from the ATS posting API, or None."""
    u = urllib.parse.urlparse(url or "")
    q = urllib.parse.parse_qs(u.query)
    parts = [p for p in u.path.split("/") if p]
    try:
        if "greenhouse.io" in u.netloc:
            if parts[:2] == ["embed", "job_app"]:
                tok, jid = q["for"][0], q["token"][0]
            else:
                tok, jid = parts[0], parts[parts.index("jobs") + 1]
            j = _get("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s" % (tok, jid))
            if j.get("first_published"):
                return _iso(dt.datetime.fromisoformat(j["first_published"])), "greenhouse first_published"
        elif u.netloc == "jobs.ashbyhq.com":
            board, jid = parts[0], parts[1]
            for j in _get("https://api.ashbyhq.com/posting-api/job-board/%s" % board).get("jobs", []):
                if j.get("id") == jid and j.get("publishedAt"):
                    return _iso(dt.datetime.fromisoformat(j["publishedAt"].replace("Z", "+00:00"))), "ashby publishedAt"
        elif u.netloc == "jobs.lever.co":
            j = _get("https://api.lever.co/v0/postings/%s/%s" % (parts[0], parts[1]))
            if j.get("createdAt"):
                return _iso(dt.datetime.fromtimestamp(j["createdAt"] / 1000, dt.timezone.utc)), "lever createdAt"
    except Exception as e:
        # a blank posted ranks the role as older than a week: say why it stayed blank
        print("posted: ATS lookup failed for %s (%s: %s)" % (url, type(e).__name__, str(e)[:80]), file=sys.stderr)
        return None
    return None


def _front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    meta = {}
    for line in m.group(1).split("\n"):   # front matter lines end at \n only, as in jobfiles.frontmatter (#5)
        k, _, v = line.partition(":")
        meta[k.strip()] = v.split(" #")[0].strip().strip('"')
    return m, meta


def set_posted(text, iso, raw):
    m, _ = _front(text)
    lines = [l for l in m.group(1).split("\n") if not l.startswith("posted_raw:")]
    # page / API text: one formatted line each, so it cannot add front matter keys (#5)
    new = ["posted: %s" % jobfiles.fm_val(iso), "posted_raw: %s" % jobfiles.fm_val(str(raw or "").replace('"', "'"), quote=True)]
    if not any(l.startswith("posted:") for l in lines):
        # older files have no posted line: put it after found
        i = next((k + 1 for k, l in enumerate(lines) if l.startswith("found:")), len(lines))
        lines[i:i] = ["posted:"]
    out = []
    for l in lines:
        out += new if l.startswith("posted:") else [l]
    return "---\n" + "\n".join(out) + "\n---\n" + text[m.end():]


def load_cards(files):
    """{job_id: [(label_text, seen_at), ...]} from card / JD-page dumps."""
    seen = {}
    for f in files:
        mtime = dt.datetime.fromtimestamp(os.path.getmtime(f)).astimezone()
        for jid, v in json.load(open(f, encoding="utf-8")).items():
            if not isinstance(v, dict):
                continue
            at = dt.datetime.fromisoformat(v["seen_at"]) if v.get("seen_at") else mtime
            text = " ".join(v.get("lines", [])) + " " + (v.get("head") or "")
            seen.setdefault(jid, []).append((text, at))
    return seen


def backfill(card_files, write):
    cards = load_cards(card_files)
    # jobs/ and jobs/parked/ (the active set; found files scored under 6 live in parked/)
    for p in sorted(glob.glob(os.path.join(JOBS, "*.md")) + glob.glob(os.path.join(JOBS, "parked", "*.md"))):
        text = open(p, encoding="utf-8").read()
        _, meta = _front(text)
        if "T" in meta.get("posted", "") and meta.get("posted_raw", "").startswith(("greenhouse", "ashby", "lever")):
            continue
        ats = from_ats(meta.get("apply_url")) or from_ats(meta.get("url"))
        jid = re.search(r"jobs/view/(\d+)", meta.get("url", ""))
        lis = [x for x in (from_label(t, at) for t, at in cards.get(jid.group(1) if jid else "", [])) if x]
        li = next((x for x in lis if '"Reposted' in x[1]), lis[0] if lis else None)
        if ats:
            got = (ats[0], "%s; %s" % (ats[1], li[1]) if li else ats[1])
        elif li and '"Reposted' in li[1]:
            got = ("", li[1] + "; original date unknown")
        else:
            got = li
        if not got:
            print("  --", os.path.basename(p), "posted=%s (no source)" % meta.get("posted", ""))
            continue
        print("  OK", os.path.basename(p), meta.get("posted", "") or "-", "->", got[0], "|", got[1])
        if write:
            open(p, "w", encoding="utf-8", newline="\n").write(set_posted(text, *got))


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] != "backfill":
        sys.exit(__doc__)
    files = [args[i + 1] for i, a in enumerate(args) if a == "--cards"]
    backfill(files, "--write" in args)
