"""What needs the user: rebuild NEEDS-YOU.md from the active job files and push it to the phone when it changed.
No browser. Run at the end of every pipeline / loop cycle (through Telegram, toolkit/cli/tg.py).

    python -I -X utf8 toolkit/cli/digest.py [--extra "LinkedIn checkpoint: stopped LinkedIn"] [--submitted 3]
        [--new-hours 3] [--remind-hours 12] [--push | --no-push] [--dry]

Items, most urgent first:
  deadline   any active file whose deadline: is within 48 h (assessments, offers)
  needs you  status ready_for_review: hold: (set_status.py --hold), else the first Open questions bullet, else the
             last Notes line
  new 8+     status ready_to_fill, score >= 8, posted within --new-hours, not filled yet
  extra      one line per --extra (blockers this cycle: login wall, CAPTCHA, Edge down)
NEEDS-YOU.md (gitignored) is rewritten every run. A push goes out (toolkit/cli/tg.py) when an item appears that
the last push did not have, or every --remind-hours while items stay open; it is skipped when nothing is open, and
--submitted N only adds "submitted N" to a push that is going out anyway. State: pipeline/.notify-state.json.
Messages are detailed (company, role, what to do), never answers.md content, codes, passwords or resume text.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import submit_policy  # noqa: E402
import tg  # noqa: E402
from tg_nudge import redact

PIPE = jobfiles.PIPELINE
OUT = os.path.join(PIPE, "NEEDS-YOU.md")
STATE = os.path.join(PIPE, ".notify-state.json")
NOW = datetime.datetime.now().astimezone()


def _dt(s):
    try:
        d = datetime.datetime.fromisoformat(str(s).strip().strip('"').replace("Z", "+00:00"))
        return d if d.tzinfo else d.astimezone()
    except ValueError:
        return None


def _section(text, name):
    m = re.search(rf"^## {re.escape(name)}\s*\n(.*?)(?=^## |\Z)", jobfiles.head(text), re.M | re.S)   # above the JD (#7)
    return [l.strip() for l in (m.group(1) if m else "").splitlines() if l.strip()]


def _short(s, n=110):
    s = re.sub(r"\s+", " ", re.sub(r"^[-*]\s*", "", s)).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _clean(value):
    """Posting fields reach the terminal and the phone: control and line-break characters become one space."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", str(value)).strip()


def _https(url):
    """True for a url that may become a phone button (Centoist #10): https only, no whitespace or control characters."""
    return bool(tg.HTTPS_URL.fullmatch(url or ""))


def items(new_hours):
    out = []
    for p in jobfiles.paths(closed=False):
        text = open(p, encoding="utf-8").read()
        fm = jobfiles.frontmatter(text)
        who = f"{_clean(fm.get('company', '?'))}: {_clean(fm.get('title', '?'))}"
        link = fm.get("apply_url") or fm.get("url") or ""
        dl = _dt(fm.get("deadline") or "")
        if dl and NOW <= dl <= NOW + datetime.timedelta(hours=48):
            hrs = (dl - NOW).total_seconds() / 3600
            out.append(dict(kind="deadline", key=f"deadline|{os.path.basename(p)}|{dl.isoformat()}",
                            line=f"{who}, deadline in {hrs:.0f} h ({dl.strftime('%a %b %d %H:%M')})", link=link))
        st = fm.get("status")
        if st == "ready_for_review":
            why = fm.get("hold") or next(iter(_section(text, "Open questions")), "") or \
                (_section(text, "Notes") or ["held, see Notes"])[-1]
            out.append(dict(kind="needs you", key=f"hold|{os.path.basename(p)}|{_short(why, 60)}",
                            line=f"{who}: {_short(redact(_clean(why))[0])}", link=link))
        elif st == "ready_to_fill":
            try:
                score = int(fm.get("score") or 0)
            except ValueError:
                score = 0
            posted = _dt(fm.get("posted") or "")
            if score >= 8 and posted and NOW - posted <= datetime.timedelta(hours=new_hours):
                age = (NOW - posted).total_seconds() / 3600
                out.append(dict(kind="new 8+", key=f"new|{os.path.basename(p)}",
                                line=f"{who} (score {score}, posted {age:.0f} h ago)", link=link))
    order = {"deadline": 0, "needs you": 1, "new 8+": 2, "extra": 3}
    return sorted(out, key=lambda i: order[i["kind"]])


def write_md(its, submitted, hold=""):
    lines = [f"# Needs you ({NOW.strftime('%Y-%m-%d %H:%M')})", "",
             "Rebuilt by `toolkit/cli/digest.py` after every pipeline cycle. Not committed.", ""]
    if hold:
        lines += [hold, ""]
    if submitted:
        lines += [f"Submitted this cycle: {submitted}", ""]
    if not its:
        lines += ["Nothing waiting on you."]
    for kind in ("deadline", "needs you", "new 8+", "extra"):
        sel = [i for i in its if i["kind"] == kind]
        if sel:
            lines += [f"## {kind} ({len(sel)})", ""] + [f"- {i['line']}" + (f"  <{_clean(i['link'])}>" if i["link"] else "")
                                                       for i in sel] + [""]
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines).rstrip() + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", action="append", default=[], help="a blocker line for this cycle (repeatable)")
    ap.add_argument("--submitted", type=int, default=0, help="applications submitted this cycle (info only)")
    ap.add_argument("--new-hours", type=float, default=3)
    ap.add_argument("--remind-hours", type=float, default=12)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--push", action="store_true", help="push even if nothing changed")
    g.add_argument("--no-push", action="store_true")
    ap.add_argument("--dry", action="store_true", help="print the push instead of sending it; state untouched")
    a = ap.parse_args()

    its = items(a.new_hours) + [dict(kind="extra", key="extra|" + x, line=_clean(x), link="")
                               for x in a.extra]
    hold = submit_policy.hold_all_status()
    write_md(its, a.submitted, hold)
    print(open(OUT, encoding="utf-8").read())

    st = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    keys = sorted(i["key"] for i in its)
    fresh = [i for i in its if i["key"] not in set(st.get("keys", []))]
    last = _dt(st.get("at") or "")
    due_reminder = bool(its) and (not last or NOW - last >= datetime.timedelta(hours=a.remind_hours))
    if a.no_push or not its or not (a.push or fresh or due_reminder):
        print("digest: no push (" + ("nothing open" if not its else "nothing new") + ")", file=sys.stderr)
        return
    lead = fresh or its
    urgent = any(i["kind"] in ("deadline", "needs you", "extra") for i in fresh)
    n_you = sum(1 for i in its if i["kind"] in ("deadline", "needs you", "extra"))
    title = (f"{n_you} need you" if n_you else "New strong roles") + (f" · submitted {a.submitted}" if a.submitted else "")
    body = "\n".join(("• " if i in fresh else "· ") + i["line"] for i in lead[:6])
    if len(its) > len(lead[:6]):
        body += f"\n+{len(its) - len(lead[:6])} more in NEEDS-YOU.md"
    if not fresh:
        body = "Reminder, still open:\n" + body
    if hold:
        body = hold + "\n" + body
    new_role = next((i for i in lead if i["kind"] == "new 8+" and _https(i["link"])), None)
    if new_role and redact(new_role["link"]) != (new_role["link"], False):
        new_role = None
    ok = tg.send(redact(body)[0], title=redact(title)[0], priority="high" if urgent else "default",
                     tags="warning" if urgent else "briefcase", click=new_role["link"] if new_role else None,
                     actions=[("Open posting", new_role["link"])] if new_role else None, dry=a.dry)
    if ok and not a.dry:
        json.dump({"at": NOW.isoformat(timespec="seconds"), "keys": keys,
                   "sig": hashlib.sha1("|".join(keys).encode()).hexdigest()[:12]}, open(STATE, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()
