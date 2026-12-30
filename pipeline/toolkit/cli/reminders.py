"""Calendar reminders for job deadlines (assessment / offer / extension expiry): writes an .ics file to import into
Google Calendar (or open in Outlook). No browser, no Google account access, nothing sent anywhere.

    python -I -X utf8 toolkit/cli/reminders.py list                       # upcoming deadline: fields, time left
    python -I -X utf8 toolkit/cli/reminders.py ics [JOBFILE ...] [--out PATH] [--before 2d,1d,6h,1h] [--split] [--links]
    python -I -X utf8 toolkit/cli/reminders.py add "TITLE" 2099-01-01T12:00:00Z [--url U] [--note N] [--out PATH] ...

ics: one event per job file with a future `deadline:` (default: every active job that has one), all in one file so
     the user imports it once. The event starts at the deadline (15 min long) and carries one alarm per --before
     offset (default 2 days, 1 day, 6 hours, 1 hour before; Google allows at most 5 notifications per event).
add: the same for a deadline that is not on a job file (an interview slot, a recruiter call).
--split   also writes each reminder as its own short event at the reminder time ("... due in 6 hours"), for when
          an import drops the alarms: those events then fire on the calendar's own default notification.
--links   prints a Google Calendar "create event" link per deadline (opens a prefilled form; it cannot carry alarms).

Default output: pipeline/reminders/deadlines.ics (gitignored). Import it: calendar.google.com -> Settings ->
Import & export -> Import, pick the file and the calendar. Each event's UID is stable per job + kind, so a
re-import after an extension updates the event instead of adding a second one. After the first import, open the
event and check its notifications list; if it is empty, the import dropped the alarms: re-run with --split.
When the job-search browser is signed in to Google Calendar, `toolkit/run/gcal.py STEP=import FILE=<ics>` imports it
and `STEP=event` checks the alarms.
"""
import datetime
import hashlib
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles

OUT = os.path.join(jobfiles.PIPELINE, "reminders", "deadlines.ics")


def _jobs_rel(f):
    """The file's path below jobs/ (parked/x.md, closed/applied/x.md); the basename when it is not under jobs/."""
    try:
        r = os.path.relpath(os.path.abspath(f), jobfiles.JOBS).replace("\\", "/")
    except ValueError:   # another drive
        return os.path.basename(f)
    return os.path.basename(f) if r.startswith("..") or os.path.isabs(r) else r


BEFORE = "2d,1d,6h,1h"
UNITS = {"d": "days", "h": "hours", "m": "minutes"}
KINDS = {"assessment": "assessment", "offer": "offer", "interview": "interview"}


def offsets(spec):
    """'2d,1d,6h,1h' -> [timedelta(days=2), ...], largest first."""
    out = []
    for p in filter(None, (s.strip() for s in spec.split(","))):
        m = re.fullmatch(r"(\d+)([dhm])", p)
        if not m:
            sys.exit(f"bad --before entry {p!r}: use e.g. 2d, 6h, 30m")
        out.append(datetime.timedelta(**{UNITS[m.group(2)]: int(m.group(1))}))
    if len(out) > 5:
        print("warning: Google Calendar keeps at most 5 notifications per event", file=sys.stderr)
    return sorted(set(out), reverse=True)


def human(td):
    s = int(td.total_seconds())
    for n, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s % n == 0 and s >= n:
            k = s // n
            return f"{k} {unit}{'s' if k != 1 else ''}"
    return f"{s} seconds"


def trigger(td):
    s = int(td.total_seconds())
    if s % 86400 == 0:
        return f"-P{s // 86400}D"
    if s % 3600 == 0:
        return f"-PT{s // 3600}H"
    return f"-PT{s // 60}M"


def esc(t):
    """RFC 5545 TEXT: backslash, ';', ',' and LF escaped; CR and every other control character or Unicode line
    separator dropped, so a job file value can never start a property of its own (#5)."""
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]", "", str(t or ""))
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """RFC 5545: lines of at most 75 octets, continuations start with a space."""
    b = line.encode("utf-8")
    out, first = [], True
    while b:
        n = 75 if first else 74
        while n < len(b) and (b[n] & 0xC0) == 0x80:   # do not split a UTF-8 character
            n -= 1
        out.append((b"" if first else b" ") + b[:n])
        b, first = b[n:], False
    return b"\r\n".join(out).decode("utf-8")


def utc(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def shown(dt):
    """Deadline as written in the email (its own offset) plus local time."""
    loc = dt.astimezone()
    own = dt.strftime("%a %b %d %Y %I:%M %p") + f" (UTC{dt.strftime('%z')[:3]}:{dt.strftime('%z')[3:]})"
    return own if loc.utcoffset() == dt.utcoffset() else own + "; local " + loc.strftime("%a %b %d %I:%M %p")


def vevent(uid, start, minutes, summary, desc, url, alarms, stamp):
    end = start + datetime.timedelta(minutes=minutes)
    lines = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"SEQUENCE:{int(datetime.datetime.now().timestamp()) // 60}",
             f"DTSTART:{utc(start)}", f"DTEND:{utc(end)}", f"SUMMARY:{esc(summary)}", f"DESCRIPTION:{esc(desc)}",
             "TRANSP:TRANSPARENT"]
    url = jobfiles.valid_http_url(url)   # http(s) only, no spaces or control characters (#5)
    if url:
        lines.append(f"URL:{url}")
    for td, label in alarms:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(label)}", f"TRIGGER:{trigger(td)}", "END:VALARM"]
    return lines + ["END:VEVENT"]


def deadline(fm):
    try:
        dt = datetime.datetime.fromisoformat(fm.get("deadline", ""))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.astimezone()   # no offset written: treat as local time


def from_jobs(files):
    """[(key, when, summary, description, url)] for job files with a deadline:"""
    now = datetime.datetime.now().astimezone()
    out = []
    for f in files:
        fm = jobfiles.read(f)
        when = deadline(fm)
        if not when:
            if files is not None and fm.get("deadline"):
                print(f"skip {os.path.basename(f)}: unreadable deadline {fm['deadline']!r}", file=sys.stderr)
            continue
        if when <= now:
            print(f"skip {os.path.basename(f)}: deadline {fm['deadline']} has passed", file=sys.stderr)
            continue
        kind = KINDS.get(fm.get("outcome"), "deadline")
        what = f"{fm.get('company', '?')} {kind}"
        desc = "\n".join([f"{fm.get('company')} - {fm.get('title')}", f"{kind.capitalize()} expires {shown(when)}.",
                          "Job file: pipeline/jobs/" + _jobs_rel(f)])
        out.append((os.path.basename(f) + "|" + kind, when, f"DUE: {what} ({fm.get('title')})", desc, fm.get("url")))
    return out


def build(items, before, split):
    stamp = utc(datetime.datetime.now().astimezone())
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//centoist//reminders//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Job deadlines"]
    for key, when, summary, desc, url in items:
        uid = hashlib.sha1(key.encode()).hexdigest()[:20] + "@centoist"
        short = summary.split(" (")[0].replace("DUE: ", "")
        alarms = [(td, f"{short} due in {human(td)}") for td in before]
        lines += vevent(uid, when, 15, summary, desc, url, alarms, stamp)
        if split:
            for td, label in alarms:
                r_uid = hashlib.sha1(f"{key}|{td}".encode()).hexdigest()[:20] + "@centoist"
                lines += vevent(r_uid, when - td, 5, label, desc, url, [(datetime.timedelta(0), label)], stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


def gcal_link(when, summary, desc):
    q = {"action": "TEMPLATE", "text": summary, "details": desc,
         "dates": f"{utc(when)}/{utc(when + datetime.timedelta(minutes=15))}"}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def write_out(items, a):
    if not items:
        sys.exit("no future deadlines to write")
    out = os.path.abspath(opt(a, "--out", OUT))
    before = offsets(opt(a, "--before", BEFORE))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as fh:
        fh.write(build(items, before, "--split" in a))
    for _, when, summary, desc, _ in items:
        print(f"{shown(when):55} {summary}")
        if "--links" in a:
            print("   ", gcal_link(when, summary, desc))
    print(f"\n{len(items)} event(s), reminders {', '.join(human(t) for t in before)} before"
          f"{' (+ separate reminder events)' if '--split' in a else ''}\nwrote {out}")


def opt(a, name, default):
    if name in a:
        i = a.index(name)
        if i + 1 >= len(a):
            sys.exit(f"{name} needs a value")
        return a[i + 1]
    return default


def positional(a):
    vals = {"--out", "--before", "--url", "--note"}
    return [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in vals)]


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd, rest = a[0], a[1:]
    if cmd == "list":
        now = datetime.datetime.now().astimezone()
        for f in jobfiles.paths(closed=False):
            fm = jobfiles.read(f)
            when = deadline(fm)
            if when:
                left = when - now
                tag = "PASSED" if left.total_seconds() < 0 else f"{left.days}d {left.seconds // 3600}h left"
                print(f"{tag:14} {shown(when):55} {os.path.basename(f)}")
    elif cmd == "ics":
        files = [jobfiles.find(p) for p in positional(rest)] or jobfiles.paths(closed=False)
        write_out(from_jobs(files), rest)
    elif cmd == "add":
        pos = positional(rest)
        if len(pos) != 2:
            sys.exit('add needs "TITLE" and an ISO time with offset, e.g. 2099-01-01T12:00:00Z')
        when = datetime.datetime.fromisoformat(pos[1])
        when = when if when.tzinfo else when.astimezone()
        desc = "\n".join(filter(None, [opt(rest, "--note", ""), f"Due {shown(when)}."]))
        write_out([("add|" + pos[0], when, "DUE: " + pos[0], desc, opt(rest, "--url", None))], rest)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
