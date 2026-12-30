"""Print the triage-relevant sentences (years, sponsorship, clearance, pay, location) of every fetched JD.
No browser.

    python -I -X utf8 toolkit/cli/scan_jds.py WORK/jds.json [JOB_ID ...] > WORK/scan.txt

Read the output, then open full requirement sections only for plausible 6+ roles.
Each JD's sentences print in an untrusted fence, the title and apply url on one line, and a closing reminder after the
last one (toolkit/prompt_fence.py, Centoist #9).
"""
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import prompt_fence  # noqa: E402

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
    print('\n##', prompt_fence.sanitize_line(jid), prompt_fence.sanitize_line(v.get('title', '')[:90]), '|', prompt_fence.sanitize_line(ap[:90]))
    seen, lines = set(), []
    for s in re.split(r'(?<=[.;\n])\s+', v.get('jd', '')):
        s = s.strip()
        if pat.search(s) and not skip.search(s) and s not in seen and len(s) < 300:
            seen.add(s); lines.append('  - ' + s[:220])
    if lines:
        print(prompt_fence.fence('\n'.join(lines), 'POSTING', headings=True))
print('\n' + prompt_fence.reminder())
