"""Add cap-research results to application-limits.md -> "Checked: no known cap" (dated today, sorted, no duplicates).
No browser. The parent runs it after a cap-research subagent reports; caps with a source go in the main table by hand.

    python -I -X utf8 toolkit/cli/limits_checked.py "Example Corp|Greenhouse form questions, web|" "Acme Inc|careers FAQ|FAQ allows several roles"
    python -I -X utf8 toolkit/cli/limits_checked.py --refresh "Example Corp"      # re-date an existing row

Each argument is "Company|Searched|Notes". An existing company row is left alone unless --refresh names it.
"""
import argparse
import datetime
import os

import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile
ap = argparse.ArgumentParser()
ap.add_argument("rows", nargs="*")
ap.add_argument("--refresh", nargs="*", default=[])
ap.add_argument("--file", default=_profile.APPLICATION_LIMITS)
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

today = datetime.date.today().isoformat()
s = open(a.file, encoding="utf-8").read()
head = "| Company | Checked | Searched | Notes |\n|---|---|---|---|\n"
i = s.index(head) + len(head)
j = s.find("\n\n", i)
j = len(s.rstrip("\n")) if j < 0 else j
rows = [r for r in s[i:j].split("\n") if r.strip()]
name = lambda r: r.split("|")[1].strip().lower()
have = {name(r) for r in rows}
added = []
for arg in a.rows:
    parts = (arg.split("|") + ["", ""])[:3]
    c, src, note = (p.strip() for p in parts)
    if c.lower() in have:
        print("exists:", c); continue
    rows.append("| %s | %s | %s | %s |" % (c, today, src, note)); have.add(c.lower()); added.append(c)
for c in a.refresh:
    for k, r in enumerate(rows):
        if name(r) == c.lower():
            cells = r.split("|"); cells[2] = " %s " % today; rows[k] = "|".join(cells); added.append(c + " (re-dated)")
rows.sort(key=name)
out = s[:i] + "\n".join(rows) + s[j:]
if a.dry:
    print("\n".join(r for r in rows if any(x.split(" (")[0].lower() == name(r) for x in added)))
else:
    open(a.file, "w", encoding="utf-8", newline="").write(out)
print("added:", added or "nothing")
