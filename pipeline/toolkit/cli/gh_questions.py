"""Greenhouse questions from the board API, no browser.

    python -I -X utf8 toolkit/cli/gh_questions.py {token}/{job_id} [...]
"""
import json, sys, urllib.request
for tok, jid in [a.split('/') for a in sys.argv[1:]]:
    try:
        j = json.load(urllib.request.urlopen(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs/{jid}?questions=true", timeout=20))
    except Exception as e:
        print('==', tok, jid, 'ERR', e); continue
    print('==', tok, jid, j.get('title'), '|', j.get('location', {}).get('name'))
    for q in j.get('questions', []):
        opts = [v['label'] for f in q['fields'] for v in f.get('values', [])]
        print('  ', '*' if q['required'] else ' ', q['label'][:150], '|', [f['type'] for f in q['fields']], '|', '; '.join(opts)[:200])
    for c in j.get('compliance', []) or []:
        print('  compliance:', c.get('type'), [q['label'][:60] for q in c.get('questions', [])])
    for dq in j.get('demographic_questions', {}).get('questions', []) if j.get('demographic_questions') else []:
        print('  demo:', dq['label'][:80], dq.get('required'))
