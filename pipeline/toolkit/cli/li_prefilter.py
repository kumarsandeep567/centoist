"""Pre-filter LinkedIn search cards before opening postings (card text only, no browser).

    python -I -X utf8 toolkit/cli/li_prefilter.py WORK/cards.json WORK/keep.json [--max 30] [-v]

Drops: duplicates of jobs/ + jobs/closed/ (company key + normalized title, boards_common.known), staffing /
reseller posters (AGENCY plus LI_AGENCY below), hard excludes and optional seniority and clearance filters. Keeps the newest first (card age label) and writes at most --max ids (the LinkedIn discovery cap).
`search_cards(..., window="r3600")` still returns cards up to ~24 h old, so sorting by age matters.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards_common import AGENCY, EXCLUDE, EXCLUDED_EMPLOYERS, _compile_patterns, _settings, ckey, known, norm  # noqa: E402

import profile as _profile  # noqa: E402

# Optional key in profile/settings.json for extra LinkedIn staffing / reseller patterns (defaults to empty):
#   "li_agency_patterns": ["example staffing", "\\breseller\\b"]
LI_AGENCY = _compile_patterns(_settings().get("li_agency_patterns"))
CLEARANCE = re.compile(r"\bTS/SCI\b|\bpolygraph\b|\bCI poly\b|\bclearance\b", re.I)
# staff, but not "Member of Technical Staff"
SENIOR = re.compile(r"\b(senior|sr\.?|staff(?<!technical staff)|principal|lead|director|manager|head)\b", re.I)
SENIOR_PAY = re.compile(r"\$2\d\dK/yr - \$[34]\d\dK")

ap = argparse.ArgumentParser()
ap.add_argument("cards")
ap.add_argument("out")
ap.add_argument("--max", type=int, default=30)
ap.add_argument("-v", action="store_true")
a = ap.parse_args()

cards = json.load(open(a.cards, encoding="utf-8"))
urls, keys = known()


def minutes(lines):
    for x in lines:
        m = re.match(r"^(\d+) (minute|hour|day|week)s? ago$", x)
        if m:
            return int(m.group(1)) * {"minute": 1, "hour": 60, "day": 1440, "week": 10080}[m.group(2)]
    return 10 ** 6


restrict = _profile.citizen_restriction_applies()
drop_senior = _profile.setting("drop_senior_titles", False)
keep, drop = [], []
for jid, v in cards.items():
    L = v["lines"]
    if len(L) > 1 and "(Verified job)" in L[0]:
        L = L[1:]
    title, company = L[0], (L[1] if len(L) > 1 else "")
    why = None
    if "https://www.linkedin.com/jobs/view/%s" % jid in urls or ckey(company) + "|" + norm(title) in keys:
        why = "dup"
    elif LI_AGENCY.search(company) or AGENCY.search(company):
        why = "agency"
    elif EXCLUDED_EMPLOYERS.search(company):
        why = "excluded employer (settings)"
    elif restrict and CLEARANCE.search(title):
        why = "clearance"
    elif drop_senior and SENIOR.search(title):
        why = "senior"
    elif EXCLUDE.search(title):
        why = "exclude"
    elif drop_senior and SENIOR_PAY.search(" ".join(L)):
        why = "senior pay band"
    (drop if why else keep).append((minutes(L), jid, title, company, why or ""))
keep.sort()
for m, jid, t, c, _ in keep[:a.max]:
    print("KEEP %s | %s | %s | %s min" % (jid, t[:60], c[:30], m))
if a.v:
    for m, jid, t, c, w in keep[a.max:]:
        print("OVER CAP %s | %s | %s" % (jid, t[:60], c[:30]))
    for m, jid, t, c, w in drop:
        print("DROP %-8s %s | %s" % (w, t[:60], c[:30]))
json.dump([k[1] for k in keep[:a.max]], open(a.out, "w"))
print("%d cards: %d kept (%d over cap), %d dropped (%s)" % (
    len(cards), min(len(keep), a.max), max(0, len(keep) - a.max), len(drop),
    ", ".join("%s %d" % (w, sum(1 for d in drop if d[4] == w)) for w in sorted({d[4] for d in drop}))))
