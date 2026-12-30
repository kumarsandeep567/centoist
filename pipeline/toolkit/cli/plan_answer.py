"""Write answers into a form_prep.py plan (WORK/plan.json) before the fill step. No browser.

    python -I -X utf8 toolkit/cli/plan_answer.py WORK/plan.json "Company|label prefix|answer" ... [--src "cycle 14:26"]
    python -I -X utf8 toolkit/cli/plan_answer.py WORK/plan.json --left      # print what is still ask / consent / essay

Each answer must come from answers.md, the resume or a posted salary range (modes/fill.md -> What you may type); this only
records it. The label prefix matches the start of the field label (case-insensitive, whitespace collapsed); for a field
with options, the answer picks the option that starts with it (so "Illinois" matches "Illinois \xa0").
Matched fields become kind=auto with the answer and a src note. Prints what is left afterwards. Replaces the
per-cycle scratchpad ans.py.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile


def norm(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip().lower()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("answers", nargs="*", help="Company|label prefix|answer")
    ap.add_argument("--src", default=f"{_profile.rel(_profile.ANSWERS_MD)} / resume")
    ap.add_argument("--left", action="store_true", help="only print the fields still open")
    a = ap.parse_args()
    d = json.load(open(a.plan, encoding="utf-8"))
    entries = d if isinstance(d, list) else list(d.values())
    miss = []
    for spec in a.answers:
        try:
            comp, lab, ans = spec.split("|", 2)
        except ValueError:
            sys.exit("bad answer %r (want Company|label prefix|answer)" % spec)
        hit = False
        for e in entries:
            if norm(e["company"]) != norm(comp):
                continue
            for f in e["fields"]:
                if not norm(f["label"]).startswith(norm(lab)):
                    continue
                # a consent box is the user's tick and an essay is a held draft: a label prefix never turns either
                # into an auto answer
                if f.get("kind") in ("consent", "essay"):
                    miss.append("%s | %s: a %s field, not set from the plan (the user's)" % (comp, f["label"][:50], f["kind"]))
                    hit = True
                    continue
                v = ans
                opts = [o if isinstance(o, str) else o.get("label", "") for o in (f.get("options") or [])]
                if opts:
                    m = [o for o in opts if norm(o).startswith(norm(ans))]
                    if not m:
                        miss.append("%s | %s: no option starting %r in %s" % (comp, f["label"][:50], ans, opts[:8]))
                        continue
                    v = m[0]
                f["answer"], f["kind"], f["src"] = v, "auto", a.src
                hit = True
        if not hit and not any(m.startswith(comp + " | " + lab[:20]) for m in miss):
            miss.append("%s | %s: no such field" % (comp, lab))
    if a.answers:
        json.dump(d, open(a.plan, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for m in miss:
        print("NOT SET:", m)
    for e in entries:
        left = [f["label"][:60] for f in e["fields"] if f.get("kind") in ("ask", "consent", "confirm", "essay")]
        print("%s | left: %s" % (e["company"], left or "none"))


if __name__ == "__main__":
    sys.exit(main())
