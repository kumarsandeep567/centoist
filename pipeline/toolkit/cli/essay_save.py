"""Save the user's own submitted essay answers in the profile essays directory under the job filename. No browser.

    python -I -X utf8 toolkit/cli/essay_save.py jobs/FILE.md ANSWERS.json [--form "Greenhouse (examplecorp/1234567)"]
    python -I -X utf8 toolkit/cli/essay_save.py jobs/FILE.md ANSWERS.json --out PATH.md --force

ANSWERS.json is [{"prompt": ..., "answer": ...}] as the form holds it at submit: `toolkit/run/greenhouse.py STEP=send
SAVE=...` writes it for Greenhouse; for other forms read the boxes with js() and write the same shape. Each answer is
paired with the job file's draft for the closest prompt (jobfiles.essays). The file gets, per prompt: the user's answer
verbatim, Claude's draft, and a "What changed from Claude's draft" stub. Fill that stub in by hand (what the user
kept, cut, reframed; new facts that live only in their answer), then add anything new about their voice to
the essays STYLE.md file (modes/tailor.md -> Essay drafts). Refuses to overwrite an existing file without --force.
"""
import argparse
import datetime
import difflib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import profile as _profile

ap = argparse.ArgumentParser()
ap.add_argument("job")
ap.add_argument("answers")
ap.add_argument("--form", default="", help="where the answers were submitted (ATS and board / job id)")
ap.add_argument("--out")
ap.add_argument("--force", action="store_true")
a = ap.parse_args()

text = open(a.job, encoding="utf-8").read()
fm = jobfiles.frontmatter(text)
company, title = str(fm.get("company") or "").strip('"'), str(fm.get("title") or "").strip('"')
out = a.out or _profile.ESSAYS / os.path.basename(a.job)
if not a.out:
    _profile.ESSAYS.mkdir(parents=True, exist_ok=True)
if os.path.exists(out) and not a.force:
    raise SystemExit("%s exists (pass --force to overwrite, or edit it by hand)" % out)
answers = json.load(open(a.answers, encoding="utf-8"))
if isinstance(answers, dict):
    # {prompt: answer} is accepted too; run/wellfound.py and run/greenhouse.py write the list form
    answers = [{"prompt": k, "answer": v} for k, v in answers.items()]
answers = [x for x in answers if (x.get("answer") or "").strip()]
drafts = jobfiles.essays(a.job)
norm = lambda s: " ".join(s.lower().split())


def draft_for(prompt):
    best, score = None, 0.0
    for p, body in drafts:
        r = difflib.SequenceMatcher(None, norm(p), norm(prompt)).ratio()
        if r > score:
            best, score = body, r
    return best if score >= 0.5 else None


today = datetime.date.today().isoformat()
parts = ["# %s - %s, %s\n" % (company, title, today),
         "Form: %s. Submitted on %s after the user composed or revised each response. Draft source:\n"
         "pipeline/jobs/%s.\n" % (a.form or "(ATS not given)", today, os.path.basename(a.job))]
for n, x in enumerate(answers, 1):
    d = draft_for(x["prompt"])
    words = len(x["answer"].split())
    parts.append("## %d. %s\n\n### User's answer (submitted, %d words)\n%s\n" % (n, x["prompt"], words, x["answer"].strip()))
    parts.append("### Claude's draft\n%s\n" % (d.strip() if d else "(no matching draft found)"))
    parts.append("### What changed from Claude's draft\nTODO: Compare both versions and identify details unique to "
                 "the submission. Use those details only for equivalent prompts. Keep them out of resumes and answers.md.\n")
open(out, "w", encoding="utf-8").write("\n".join(parts))
print("wrote %s: %d answers (%d matched a draft)" % (out, len(answers), sum(1 for x in answers if draft_for(x["prompt"]))))
