"""Blind A/B of two resume versions on one or more JDs (e.g. an old vs a rebuilt tailored copy). No browser.

    python -I -X utf8 toolkit/cli/resume_ab.py setup WORK/ab OLD.pdf NEW.pdf JOBFILE [JOBFILE ...]
    (one fresh subagent with prompts/resume_pick.md -> "Two versions"; it reads only WORK/ab/resume-A.txt,
     resume-B.txt and jds/, never key.json, and writes results/pick.json)
    python -I -X utf8 toolkit/cli/resume_ab.py report WORK/ab

setup shuffles which file is A and which is B (key.json, outside what the subagent is told to read), writes each
PDF's text as an ATS extractor sees it, and each job's JD without its compensation / benefits tail, in an untrusted
fence with a closing reminder after it (toolkit/prompt_fence.py, Centoist #9). report unblinds
results/pick.json: fits per JD as old / new, and the wins.
"""
import argparse
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import resume_eval as rev  # noqa: E402
import prompt_fence  # noqa: E402  fence each JD (#9)

TAIL = re.compile(r"^\W*(compensation|benefits|salary|pay range|equal opportunity|eeo)\b", re.I | re.M)
# optional lead word ("Key responsibilities", "Basic Qualifications") so headings aren't missed
REQ = re.compile(r"^\W*(?:(?:key|basic|minimum|core|general|job)\s+)?(responsibilities|qualifications|requirements|required|what you('ll)? (do|bring)|about the role|what is required|what (we|you) need|what we('re| are) looking for|must[- ]haves?)\b",
                 re.I | re.M)


def jd_of(path):
    txt = open(path, encoding="utf-8").read()
    jd = txt.split("\n## Job description", 1)[1] if "\n## Job description" in txt else ""
    # cut the benefits / EEO tail only after the LAST requirements heading: some postings put pay and benefits
    # first or between duties and qualifications, and cutting earlier would hide the qualifications from the judge
    req = list(REQ.finditer(jd))
    m = TAIL.search(jd, req[-1].start() if req else 0)
    return (jd[:m.start()] if m and m.start() > 500 else jd).strip()


def setup(a):
    os.makedirs(os.path.join(a.work, "jds"), exist_ok=True)
    os.makedirs(os.path.join(a.work, "results"), exist_ok=True)
    pair = [("old", a.old), ("new", a.new)]
    random.shuffle(pair)
    key = {}
    for label, (kind, pdf) in zip("AB", pair):
        open(os.path.join(a.work, "resume-%s.txt" % label), "w", encoding="utf-8").write(rev.resume_text(pdf, layout=True))
        key[label] = {"version": kind, "pdf": os.path.abspath(pdf)}
    jobs = {}
    for i, jf in enumerate(a.jobs, 1):
        jid = "J%02d" % i
        # the JD in a fence, the reminder after it outside the fence (#9)
        open(os.path.join(a.work, "jds", jid + ".md"), "w", encoding="utf-8").write(
            prompt_fence.fence(jd_of(jf), "POSTING", headings=True) + "\n\n" + prompt_fence.reminder() + "\n")
        jobs[jid] = os.path.basename(jf)
    json.dump({"labels": key, "jobs": jobs}, open(os.path.join(a.work, "key.json"), "w", encoding="utf-8"), indent=1)
    print("wrote %s: resume-A.txt, resume-B.txt, %d JD(s); key.json is for report only" % (a.work, len(jobs)))
    print("next: one fresh subagent, prompts/resume_pick.md (Two versions), pick dir %s" % os.path.abspath(a.work))


def _report_one(work):
    with open(os.path.join(work, "key.json"), encoding="utf-8") as f:
        key = json.load(f)
    with open(os.path.join(work, "results", "pick.json"), encoding="utf-8") as f:
        res = json.load(f)
    ver = {lab: v["version"] for lab, v in key["labels"].items()}
    wins = {"old": 0, "new": 0, "tie": 0}
    for r in res:
        f = {ver[k]: v for k, v in r["fit"].items()}
        best = ver.get(r.get("best"), "tie") if f.get("old") != f.get("new") else "tie"
        wins[best] += 1
        print("%s %-55s old %s / new %s  best %s  %s" % (r["id"], key["jobs"].get(r["id"], "")[:55], f.get("old"),
                                                         f.get("new"), best, (r.get("why") or "")[:90]))
        for k, ko in (r.get("knockouts") or {}).items():
            if ko:
                print("     knockouts %s: %s" % (ver[k], "; ".join(ko)))
    return wins


def report(a):
    pick = os.path.join(a.work, "results", "pick.json")
    if os.path.exists(pick):
        wins = _report_one(a.work)
        print("wins: new %(new)d, old %(old)d, ties %(tie)d" % wins)
        return
    subs = [
        name for name in sorted(os.listdir(a.work))
        if os.path.isdir(os.path.join(a.work, name))
        and (
            os.path.exists(os.path.join(a.work, name, "results", "pick.json"))
            or os.path.exists(os.path.join(a.work, name, "key.json"))
        )
    ]
    if not subs:
        _report_one(a.work)
        return
    total = {"old": 0, "new": 0, "tie": 0}
    for name in subs:
        sub = os.path.join(a.work, name)
        if os.path.exists(os.path.join(sub, "results", "pick.json")):
            print("%s:" % name)
            wins = _report_one(sub)
            for k in total:
                total[k] += wins[k]
        else:
            print("%s: no results yet" % name)
    print("wins: new %(new)d, old %(old)d, ties %(tie)d" % total)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("setup")
    s.add_argument("work")
    s.add_argument("old")
    s.add_argument("new")
    s.add_argument("jobs", nargs="+")
    r = sp.add_parser("report")
    r.add_argument("work")
    a = ap.parse_args()
    setup(a) if a.cmd == "setup" else report(a)


if __name__ == "__main__":
    main()
