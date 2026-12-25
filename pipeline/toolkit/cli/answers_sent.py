"""The answers a form carried when it was submitted (toolkit/answers_log.py).

    python -I -X utf8 toolkit/cli/answers_sent.py JOB                      show the redacted lines from the log
    python -I -X utf8 toolkit/cli/answers_sent.py JOB --add "Q|A" ...      record a page the gate cannot see
    python -I -X utf8 toolkit/cli/answers_sent.py JOB --write              put the Answers sent block in the job file
    python -I -X utf8 toolkit/cli/answers_sent.py JOB --raw                print the full local log (stays local)

The pre-submit gate records what it reads on every run, and set_status.py ... submitted writes the block. Use --add
before each Next on forms whose final page shows no answers (Taleo, Phenom, LinkedIn Easy Apply steps), one
"question|answer" per argument, then --write after the submit if set_status ran first. Add "[k=textarea]" at the end of
an answer for free text.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import answers_log
import jobfiles

args = sys.argv[1:]
if not args:
    sys.exit(__doc__)
job = jobfiles.find(args[0])
rest = args[1:]
if "--add" in rest:
    pairs = [a for a in rest[rest.index("--add") + 1:] if not a.startswith("--")]
    qa = []
    for p in pairs:
        if "|" not in p:
            sys.exit("--add takes \"question|answer\": " + p)
        q, a = p.split("|", 1)
        k = "textarea" if a.endswith("[k=textarea]") else "manual"
        qa.append({"q": q.strip(), "a": a.replace("[k=textarea]", "").strip(), "k": k})
    print("logged", len(qa), "answers ->", answers_log.record(job, "", qa, source="manual"))
if "--raw" in rest:
    for row in answers_log.entries(job):
        print(json.dumps(row, ensure_ascii=False))
elif "--write" in rest:
    b = answers_log.write_block(job)
    print(b or "nothing logged for this job in the last 96 hours")
else:
    for line in answers_log.summary(job):
        print("-", line)
