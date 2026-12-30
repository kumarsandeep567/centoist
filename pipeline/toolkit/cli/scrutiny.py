"""Scrutiny screen: why would the hiring team reject this application? No browser.

    python -I -X utf8 toolkit/cli/scrutiny.py sample OUT_DIR [--min-score 7] [--from YYYY-MM-DD] [--to YYYY-MM-DD]
                                              [--per-stratum 30] [--batches 2] [--seed 1]
    python -I -X utf8 toolkit/cli/scrutiny.py report OUT_DIR
    python -I -X utf8 toolkit/cli/scrutiny.py swap SRC_DIR OUT_DIR --resume TRACK=PDF ...
    python -I -X utf8 toolkit/cli/scrutiny.py compare A_DIR B_DIR

`swap` + `compare` test a resume revision: the same cases with every resume replaced by its track's file (run once
with the current PDFs, once with the drafts, same prompt and batches), then a paired comparison of risk, categories
and resume_wide flags. That measures whether the screener's objections go away, not real outcomes.

`sample` is the backtest: applied roles (submitted / interviewing / rejected, not role_closed) scored --min-score+,
applied in the window, split by the sponsorship answer recorded in the job notes (or the profile default). Each
stratum keeps every rejection up to half of
--per-stratum and fills the rest with the others. It writes cases/S-NN.md (blind JD + form facts + resume id),
resumes/R-N.txt (the text of the exact PDF sent, resume_file), batches/<letter>.txt and key.json (outcomes; the
subagent never reads it). One fresh subagent per batch runs prompts/scrutiny.md and writes results/<letter>.json.

`report` joins results/*.json with key.json: mean reject_risk by outcome, AUC (rejected vs not) overall and per
sponsorship stratum, and category / resume_wide counts in rejected vs not-rejected cases. "Not rejected" is mostly
silence, not success: an AUC near 0.5 means the screen does not predict rejections and should not drive tailoring.
"""
import argparse
import collections
import json
import os
import random
import re
import sqlite3
import statistics
import string
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from resume_eval import resume_text, sections  # noqa: E402
sys.path.insert(0, os.path.dirname(HERE))
import prompt_fence  # noqa: E402  fence the JD in each case file (#9)

PIPE = os.path.dirname(os.path.dirname(HERE))
import profile as _profile
import resume_archive


def _fact(value):
    return {True: "Yes", False: "No", None: "unknown"}[value]


def _form_facts():
    try:
        addr = _profile.address()
        loc = ", ".join(x for x in (addr.get("city"), addr.get("state")) if x)
    except FileNotFoundError:
        loc = ""
    relocate = _fact(_profile.yes_no("Are you willing to relocate?"))
    authorized = _fact(_profile.yes_no("Are you authorized to work in the US?"))
    return (f"Candidate location: {loc or 'unknown'}. Willing to relocate: {relocate}.\n"
            f"Authorized to work in the US: {authorized}.")


def _default_sponsorship():
    return _fact(_profile.needs_sponsorship())


def sponsorship(applied, notes):
    s = (notes or "").lower()
    yes = bool(re.search(r"sponsorship[^.;\n]{0,25}\byes\b", s))
    no = bool(re.search(r"sponsorship[^.;\n]{0,25}\bno\b", s))
    if yes and not no:
        return "Yes"
    if no and not yes:
        return "No"
    return _default_sponsorship()


def blind_jd(jd):
    jd = re.sub(r"\n{3,}", "\n\n", jd)
    keep = [s for kind, s in sections(jd) if kind != "other"]
    body = "\n".join(keep)
    return (jd if len(body) < 0.4 * len(jd) else body)[:7000]


def cmd_sample(a):
    db = sqlite3.connect(os.path.join(PIPE, "jobs.db"))
    db.row_factory = sqlite3.Row
    rows = db.execute(
        "select file, folder, company, title, location, score, status, outcome, applied, resume_file, notes, jd from apps "
        "where score >= ? and applied >= ? and applied <= ? and status in ('submitted','interviewing','rejected') "
        "and coalesce(outcome,'') != 'role_closed' and resume_file like ? and length(jd) >= 300",
        (a.min_score, a.from_, a.to, _profile.rel(_profile.RESUMES_ARCHIVE, _profile.PROFILE) + "/%")).fetchall()
    rng = random.Random(a.seed)
    strata = collections.defaultdict(lambda: ([], []))
    for r in rows:
        sp = sponsorship(r["applied"], r["notes"])
        strata[sp][0 if r["status"] == "rejected" else 1].append(r)
    picked = []
    for sp, (rej, rest) in sorted(strata.items()):
        rng.shuffle(rej)
        rng.shuffle(rest)
        take_rej = rej[:a.per_stratum // 2]
        take_rest = rest[:a.per_stratum - len(take_rej)]
        picked += [(sp, r) for r in take_rej + take_rest]
        print("sponsorship %s: %d rejected / %d others in pool; sampled %d / %d" % (
            sp, len(rej), len(rest), len(take_rej), len(take_rest)))
    rng.shuffle(picked)
    for d in ("cases", "resumes", "batches", "results"):
        os.makedirs(os.path.join(a.out, d), exist_ok=True)
    resumes, key = {}, {}
    letters = string.ascii_lowercase[:a.batches]
    batches = collections.defaultdict(list)
    form_facts = _form_facts()
    for i, (sp, r) in enumerate(picked, 1):
        cid = "S-%02d" % i
        rf = r["resume_file"]
        if rf not in resumes:
            resumes[rf] = "R-%d" % (len(resumes) + 1)
            text = resume_text(str(_profile.require(_profile.PROFILE / rf)))
            open(os.path.join(a.out, "resumes", resumes[rf] + ".txt"), "w", encoding="utf-8").write(text)
        # one-line header fields; the JD in an untrusted fence (a fake "Resume: R-N" line or heading in it is
        # quoted, so swap / kw read the real one), the reminder after it outside the fence (#9)
        one = prompt_fence.sanitize_line
        jd = prompt_fence.fence(blind_jd(r["jd"]), "POSTING", headings=True,
                                keys=("Resume:", "Company:", "Title:", "Location:", "Will you now or in the future"))
        open(os.path.join(a.out, "cases", cid + ".md"), "w", encoding="utf-8").write(
            "# %s\nCompany: %s\nTitle: %s\nLocation: %s\nResume: %s\n\n## Application form facts\n%s\n"
            "Will you now or in the future require visa sponsorship: %s\n\n## Job description\n%s\n\n%s\n" % (
                cid, one(r["company"]), one(r["title"]), one(r["location"] or "n/a"), resumes[rf], form_facts, sp,
                jd, prompt_fence.reminder()))
        key[cid] = {"file": r["file"], "folder": r["folder"], "company": r["company"], "title": r["title"],
                    "score": r["score"], "status": r["status"], "outcome": r["outcome"], "applied": r["applied"],
                    "sponsorship": sp, "resume": rf}
        batches[letters[(i - 1) % a.batches]].append(cid)
    for k, ids in batches.items():
        open(os.path.join(a.out, "batches", k + ".txt"), "w").write("\n".join(ids) + "\n")
    json.dump(key, open(os.path.join(a.out, "key.json"), "w", encoding="utf-8"), indent=1)
    print("%d cases, %d resume versions, batches %s -> %s" % (
        len(key), len(resumes), ", ".join("%s=%d" % (k, len(v)) for k, v in sorted(batches.items())), a.out))


def track_of(resume_path):
    return resume_archive.track_of(resume_path)


def cmd_swap(a):
    """Same cases and key, each case's resume replaced by its track's file from --resume track=PDF (the A/B for a
    resume revision: run the current PDFs and the drafts through the same cases, then `compare`)."""
    src = a.src
    use = dict(x.split("=", 1) for x in a.resume)
    key = json.load(open(os.path.join(src, "key.json"), encoding="utf-8"))
    for d in ("cases", "resumes", "batches", "results"):
        os.makedirs(os.path.join(a.out, d), exist_ok=True)
    rid = {}
    for t, path in sorted(use.items()):
        rid[t] = "R-%d" % (len(rid) + 1)
        open(os.path.join(a.out, "resumes", rid[t] + ".txt"), "w", encoding="utf-8").write(resume_text(path))
    for cid, v in key.items():
        t = track_of(v["resume"])
        if t not in rid:
            sys.exit(f"No --resume mapping for {v['resume']} (track {t!r})")
        body = open(os.path.join(src, "cases", cid + ".md"), encoding="utf-8").read()
        body = re.sub(r"(?m)^Resume: R-\d+$", "Resume: " + rid[t], body)
        open(os.path.join(a.out, "cases", cid + ".md"), "w", encoding="utf-8").write(body)
        v["swap_resume"] = use[t]
    json.dump(key, open(os.path.join(a.out, "key.json"), "w", encoding="utf-8"), indent=1)
    for f in os.listdir(os.path.join(src, "batches")):
        open(os.path.join(a.out, "batches", f), "w").write(open(os.path.join(src, "batches", f)).read())
    print("%d cases -> %s; resumes %s" % (len(key), a.out, ", ".join("%s=%s" % (rid[t], t) for t in sorted(rid))))


def load_results(d):
    res = {}
    for f in sorted(os.listdir(os.path.join(d, "results"))):
        if f.endswith(".json"):
            for o in json.load(open(os.path.join(d, "results", f), encoding="utf-8")):
                res[o["id"]] = o
    return res


def cmd_compare(a):
    """Paired comparison of two runs on the same cases (A = baseline, B = revision)."""
    A, B = load_results(a.a), load_results(a.b)
    key = json.load(open(os.path.join(a.a, "key.json"), encoding="utf-8"))
    ids = sorted(set(A) & set(B))
    d = [B[k]["reject_risk"] - A[k]["reject_risk"] for k in ids]
    print("%d paired cases: mean risk A %.2f -> B %.2f (mean diff %+.2f; B lower %d, same %d, higher %d)" % (
        len(ids), statistics.mean(A[k]["reject_risk"] for k in ids), statistics.mean(B[k]["reject_risk"] for k in ids),
        statistics.mean(d), sum(x < 0 for x in d), sum(x == 0 for x in d), sum(x > 0 for x in d)))
    for t in _profile.tracks():
        ks = [k for k in ids if track_of(key[k]["resume"]) == t]
        if ks:
            print("  %-5s n=%2d  A %.2f -> B %.2f" % (t, len(ks), statistics.mean(A[k]["reject_risk"] for k in ks),
                                                     statistics.mean(B[k]["reject_risk"] for k in ks)))
    for name, R in (("A", A), ("B", B)):
        dec = collections.Counter(R[k].get("decision") for k in ids)
        print("  decisions %s: %s" % (name, dict(dec)))
    ca, cb = collections.Counter(), collections.Counter()
    for k in ids:
        ca.update({x.get("category") for x in A[k].get("reasons", [])})
        cb.update({x.get("category") for x in B[k].get("reasons", [])})
    print("-- cases naming each category, A -> B")
    for c in sorted(set(ca) | set(cb), key=lambda c: cb[c] - ca[c]):
        print("  %-18s %2d -> %2d" % (c, ca[c], cb[c]))
    for name, R in (("A", A), ("B", B)):
        rw = collections.Counter()
        for k in ids:
            rw.update(s.strip().lower()[:80] for s in R[k].get("resume_wide", []))
        print("-- resume_wide %s (top 8):" % name)
        for s, n in rw.most_common(8):
            print("  %2d  %s" % (n, s))


def cmd_kw(a):
    """Literal / by-meaning required-keyword coverage of each dir's resumes over its cases' JDs (resume_eval.kw), so a
    revision that reads better to the screener is not quietly dropping words an ATS matches."""
    from resume_eval import coverage, keyword_check
    for d in a.dirs:
        key = json.load(open(os.path.join(d, "key.json"), encoding="utf-8"))
        texts, lit, sem, tot, yrs = {}, 0, 0, 0, set()
        for cid, v in key.items():
            rid = re.search(r"(?m)^Resume: (R-\d+)$", open(os.path.join(d, "cases", cid + ".md"), encoding="utf-8").read()).group(1)
            if rid not in texts:
                texts[rid] = open(os.path.join(d, "resumes", rid + ".txt"), encoding="utf-8").read()
            jd = open(os.path.join(PIPE, v["folder"], v["file"]), encoding="utf-8").read().split("\n## Job description", 1)[-1]
            kc = keyword_check(jd, texts[rid])
            l, s, t = coverage(kc)
            lit, sem, tot = lit + l, sem + s, tot + t
            yrs.add((rid, kc["resume_years"]))
        print("%-40s required literal %d/%d (%.0f%%), by meaning %d/%d (%.0f%%); engineering years read %s" % (
            os.path.basename(d.rstrip("/\\")), lit, tot, 100 * lit / max(tot, 1), sem, tot, 100 * sem / max(tot, 1),
            ", ".join("%s=%s" % x for x in sorted(yrs))))


def auc(pos, neg):
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def cmd_report(a):
    key = json.load(open(os.path.join(a.out, "key.json"), encoding="utf-8"))
    res = {}
    rd = os.path.join(a.out, "results")
    for f in sorted(os.listdir(rd)):
        if f.endswith(".json"):
            for o in json.load(open(os.path.join(rd, f), encoding="utf-8")):
                res[o["id"]] = o
    missing = sorted(set(key) - set(res))
    print("%d results for %d cases%s" % (len(res), len(key), (" (missing %s)" % ", ".join(missing)) if missing else ""))

    def label(k):
        if key[k]["status"] == "rejected":
            return "rejected"
        if key[k]["outcome"] in ("assessment", "interview", "offer"):
            return "advanced"
        return "no reply"

    groups = collections.defaultdict(list)
    for k, o in res.items():
        groups[label(k)].append(o["reject_risk"])
    for g in ("rejected", "no reply", "advanced"):
        v = groups.get(g, [])
        if v:
            print("  %-9s n=%2d  mean risk %.1f  median %s" % (g, len(v), statistics.mean(v), statistics.median(v)))
    for sp in (None, "No", "Yes", "unknown"):
        ks = [k for k in res if sp is None or key[k]["sponsorship"] == sp]
        pos = [res[k]["reject_risk"] for k in ks if label(k) == "rejected"]
        neg = [res[k]["reject_risk"] for k in ks if label(k) != "rejected"]
        x = auc(pos, neg)
        print("AUC rejected vs not, sponsorship %-4s n=%2d (%d rej): %s" % (
            sp or "all", len(ks), len(pos), "%.2f" % x if x is not None else "n/a"))
    for sp in ("No", "Yes", "unknown"):
        ks = [k for k in res if key[k]["sponsorship"] == sp]
        for d in ("advance", "maybe", "reject"):
            dk = [k for k in ks if res[k].get("decision") == d]
            if dk:
                r = sum(label(k) == "rejected" for k in dk)
                print("  sponsorship %s, decision %-7s n=%2d  actually rejected %d (%.0f%%)" % (sp, d, len(dk), r, 100 * r / len(dk)))

    def counts(ks, field):
        c = collections.Counter()
        for k in ks:
            if field == "category":
                c.update({x.get("category") for x in res[k].get("reasons", [])})
            elif field == "decisive":
                c.update({x.get("category") for x in res[k].get("reasons", []) if x.get("severity") == 3})
            elif field == "fix":
                c.update(x.get("fix") for x in res[k].get("reasons", []))
        return c

    rej = [k for k in res if label(k) == "rejected"]
    oth = [k for k in res if label(k) != "rejected"]
    for field in ("category", "decisive"):
        cr, co = counts(rej, field), counts(oth, field)
        print("-- %s: share of rejected (n=%d) vs not (n=%d) cases naming it" % (field, len(rej), len(oth)))
        for cat in sorted(set(cr) | set(co), key=lambda c: -(cr[c] / max(len(rej), 1) - co[c] / max(len(oth), 1))):
            print("  %-18s %3.0f%%  vs %3.0f%%" % (cat, 100 * cr[cat] / max(len(rej), 1), 100 * co[cat] / max(len(oth), 1)))
    print("-- fix types across all reasons:", dict(counts(list(res), "fix")))
    rw = collections.Counter()
    for o in res.values():
        rw.update(s.strip().lower()[:70] for s in o.get("resume_wide", []))
    print("-- resume_wide flags (top 10):")
    for s, n in rw.most_common(10):
        print("  %2d  %s" % (n, s))
    print("-- per case (sorted by risk)")
    for k in sorted(res, key=lambda k: -res[k]["reject_risk"]):
        o = res[k]
        print("  %s %-8s risk %2d %-7s sp=%-3s %s | %s" % (
            k, label(k), o["reject_risk"], o.get("decision", ""), key[k]["sponsorship"],
            ("%s - %s" % (key[k]["company"], key[k]["title"]))[:45], o.get("one_line", "")[:90]))


def main():
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("sample")
    s.add_argument("out")
    s.add_argument("--min-score", type=int, default=7)
    s.add_argument("--from", dest="from_", default="")
    s.add_argument("--to", default="9999-12-31")
    s.add_argument("--per-stratum", type=int, default=30)
    s.add_argument("--batches", type=int, default=2)
    s.add_argument("--seed", type=int, default=1)
    r = sp.add_parser("report")
    r.add_argument("out")
    w = sp.add_parser("swap")
    w.add_argument("src")
    w.add_argument("out")
    w.add_argument("--resume", nargs="+", required=True, help="track=PDF for each resume track")
    c = sp.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    k = sp.add_parser("kw")
    k.add_argument("dirs", nargs="+")
    a = p.parse_args()
    {"sample": cmd_sample, "report": cmd_report, "swap": cmd_swap, "compare": cmd_compare, "kw": cmd_kw}[a.cmd](a)


if __name__ == "__main__":
    main()
