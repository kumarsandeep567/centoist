"""Print the triage-relevant sentences (years, sponsorship, clearance, pay, location) of every fetched JD.
No browser.

    python -I -X utf8 toolkit/cli/scan_jds.py WORK/jds.json [JOB_ID ...] > WORK/scan.txt

Read the output, then open full requirement sections only for plausible 6+ roles.
"""
import json
import re
import sys
import urllib.parse

d = json.load(open(sys.argv[1], encoding="utf-8"))
only = set(sys.argv[2:])
pat = re.compile(r"(\d\+?\s*(?:-|–|to)?\s*\d*\+?\s*years?|sponsor|visa|citizen|clearance|green card|authoriz|\$\s?\d{2,3}[,kK]|new grad|graduat|entry|senior|phd|ph\.d|on-?site|hybrid|remote|relocat)", re.I)
skip = re.compile(r"without regard|equal opportunity", re.I)
for jid, v in d.items():
    if only and jid not in only:
        continue
    ap = ''
    for a in v.get('ap', []):
        h = a.get('href') or ''
        if 'safety/go' in h:
            ap = urllib.parse.parse_qs(urllib.parse.urlparse(h).query).get('url', [''])[0]; break
        if 'Easy Apply' in (a.get('aria') or ''):
            ap = 'EASY'
    print('\n##', jid, v.get('title', '')[:90], '|', ap[:90])
    seen = set()
    for s in re.split(r'(?<=[.;\n])\s+', v.get('jd', '')):
        s = s.strip()
        if pat.search(s) and not skip.search(s) and s not in seen and len(s) < 300:
            seen.add(s); print('  -', s[:220])
