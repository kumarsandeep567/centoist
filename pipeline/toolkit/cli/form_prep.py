"""Up-front questions for Greenhouse and Ashby: plan every form in a batch from the ATS API + the profile form-answers.json,
no browser (Workday has no public form API: workday.wd_autofill_page answers it page by page with the same rules).

    python -I -X utf8 toolkit/cli/form_prep.py JOBFILE [JOBFILE ...] [--out WORK/plan.json] [--ok F1,F2|all] [--all]

For each job: what will be auto-filled (with the rule that answered it), and what is left. Then ONE combined list
of questions for the user, grouped by question text across companies, with options and any suggested answer.
Put the user's answers into the profile form-answers.json (company-specific: add "company": "<regex>") and in answers.md,
rerun, and fill the CLEAN ones from the --out plan: greenhouse.gh_autofill(entry) / ashby.ashby_autofill(entry).

--ok F1,F2  the user OK'd the suggested 'confirm' answers (kind confirm rules, e.g. citizenship) for those job
            files (basenames, comma-separated), or --ok all
--all       print every auto answer per job (default: the count, plus any auto answer from a broad rule)
A job file whose apply_url is a company site (not a board URL) can be given as FILE@greenhouse/token/job_id or
FILE@ashby/board/job_id. An Ashby application-limit callout is printed with the job.
"""
import json
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import form_rules
import heads_up
import jobfiles
import profile as _profile

TRACK_PDF = {t: os.path.basename(_profile.resume_pdf(t)) for t in _profile.tracks()}
LEFT = ("ask", "essay", "consent", "confirm")


def posted_pay(p):
    """Ashby's posting API carries the pay band shown in the posting header even when the JD text has none.
    Returns the compensation summary string or ''. Greenhouse pay ranges live in the JD text."""
    if p.get("ats") != "ashby":
        return ""
    try:
        import urllib.request
        u = "https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % p["token"]
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
        for j in d.get("jobs", []):
            if j.get("id") == p["job_id"]:
                c = j.get("compensation") or {}
                # several location tiers: list each with its title, because the summary is only the first tier plus
                # "Multiple Ranges" (which may be in another country / currency)
                tiers = [t for t in c.get("compensationTiers") or [] if t.get("tierSummary")]
                if len(tiers) > 1:
                    return "MULTIPLE RANGES: " + " | ".join("%s: %s" % (t.get("title") or "?", t["tierSummary"]) for t in tiers) \
                        + " (use the tier for the role's location)"
                return c.get("compensationTierSummary") or c.get("scrapeableCompensationSalarySummary") or ""
    except Exception as e:
        return "unavailable (%s)" % type(e).__name__
    return ""


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    valued = {"--out", "--ok"}
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    out_path = opt("--out")
    oks = {os.path.basename(x) for x in (opt("--ok") or "").split(",") if x}
    files = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in valued)]
    rules = form_rules.load_rules()
    plans, asks = [], {}
    for arg in files:
        path, _, explicit = arg.partition("@")
        path = jobfiles.find(path)
        fm = jobfiles.read(path)
        name = os.path.basename(path)
        if os.path.isfile(path) and jobfiles.ai_hold(path):
            print(f"== {name}: {jobfiles.AI_HOLD}")
            continue
        on_li = "linkedin.com" in (fm.get("url") or "")
        ok = name in oks or "all" in oks
        ex = tuple(explicit.split("/")) if explicit else None
        # the JD's posted pay range drives the salary answer
        form_rules.set_job(fm.get("location"), rules=rules, salary=form_rules.jd_range(path), path=path)
        try:
            p = None
            for u in ([] if ex else [fm.get("apply_url"), fm.get("url")]) or [None]:
                p = form_rules.plan_for(u, fm.get("company"), on_li, rules, ok, explicit=ex)
                if p:
                    break
        except Exception as e:
            print(f"== {name}: API error {e} (closed?)"); continue
        if not p:
            print(f"== {name}: not a Greenhouse / Ashby URL ({fm.get('apply_url') or fm.get('url')}); pass FILE@ats/token/job_id")
            continue
        track = _profile.job_track(fm)
        p.update(file=os.path.relpath(path, jobfiles.PIPELINE).replace("\\", "/"), track=track,
                 resume_name=TRACK_PDF.get(track), status=fm.get("status"))
        fs = p["fields"]
        if os.path.isfile(path) and jobfiles.ai_hold(path, "\n".join(f.get("label", "") for f in fs)):
            print(f"== {name}: {jobfiles.AI_HOLD}")
            continue
        plans.append(p)
        cnt = {k: sum(1 for f in fs if f["kind"] == k) for k in ("auto", "confirm", "consent", "essay", "ask")}
        req_left = [f for f in fs if f["kind"] in LEFT and (f["required"] or f["kind"] == "consent")]
        verdict = "CLEAN" if not req_left else "NEEDS " + ", ".join(sorted({f["kind"] for f in req_left}))
        print(f"== {p['company']} | {p['title']} | {p['ats']} {p['token']}/{p['job_id']} | resume {p['track']} | {verdict}")
        if p.get("limit"):
            print(f"   APPLICATION LIMIT: {p['limit'][:200]}")
        # a required "are you located / based in X?" is a likely knockout when X does not match the profile location;
        # flag it before tailoring so the form is held for the user.
        _addr = _profile.address(rules)
        _home_terms = [str(x).strip() for x in (_addr.get("city"), _addr.get("state")) if x and str(x).strip()]
        _home_rx = re.compile("|".join(re.escape(x) for x in _home_terms), re.I) if _home_terms else None
        for f in fs:
            lab = f.get("label", "")
            if f.get("required") and re.search(r"(located|based|living|residing|live|reside) (in|within|near)", lab, re.I) \
               and not re.search(r"relocat|willing to move|commut|united states|\bu\.?s\.?\b|country", lab, re.I) \
               and not re.search(r"relocat|willing", " ".join(f.get("options") or []), re.I) \
               and not (_home_rx and _home_rx.search(lab)):
                p.setdefault("location_knockout", []).append(lab[:160])
                print(f"   LOCATION KNOCKOUT?: '{lab[:120]}' (profile location does not match; hold for the user)")
        # Knockout check: a JD open only to candidates who need no sponsorship or visa, and a form that asks visa
        # status outright = "Likely knockout", told to the user BEFORE any essay is drafted. The score stands.
        # A required link to the applicant's own writing = flag for the user.
        try:
            _t = open(path, encoding="utf-8").read()
            _jd = _t.split("## Job description", 1)[1] if "## Job description" in _t else ""
        except OSError:
            _jd = ""
        nv = heads_up.no_visa_jd(_jd)
        vq = [f.get("label", "") for f in fs if heads_up.visa_status_question(f.get("label", ""))]
        if nv and vq and _profile.needs_sponsorship() is True:
            p["likely_knockout"] = "JD: '%s'; form: '%s'" % (nv[:120], vq[0][:120])
            print(f"   LIKELY KNOCKOUT: JD excludes visa holders ('{nv[:90]}') and the form asks visa status "
                  f"('{vq[0][:90]}'); tell the user before drafting essays, write it under Gaps (the score stands)")
        # a culture red flag can sit in a form question (e.g. hours / overtime expectations): name it before tailoring
        cu = [heads_up.culture(f.get("label", "")) for f in fs]
        cu = [c for c in cu if c]
        if cu:
            print(f"   {cu[0][:200]}")
        wl = [f.get("label", "") for f in fs if f.get("required") and heads_up.writing_link_field(f.get("label", ""))]
        if wl:
            p["writing_link"] = wl[0][:160]
            print(f"   PUBLIC WRITING LINK REQUIRED: '{wl[0][:100]}' (hold for the user unless the profile lists writing links)")
        pay = posted_pay(p)
        if pay:
            p["posted_pay"] = pay
            print(f"   POSTED PAY: {pay}  (salary answers follow the settings salary rule on this)")
        print(f"   auto {cnt['auto']}, confirm {cnt['confirm']}, consent {cnt['consent']}, essay {cnt['essay']}, ask {cnt['ask']}"
              + (f" | employment block: {p['employment']}" if p.get("employment") else ""))
        for f in fs:
            if f["kind"] == "auto" and ("--all" in a or f["src"] in ("only option",)):
                print(f"     auto  {f['label'][:70]!r} = {str(f['answer'])[:50]!r}  [{f['src']}]")
        for f in fs:
            if f["kind"] in LEFT and (f["required"] or f["kind"] in ("consent", "confirm")):
                key = (f["kind"], form_rules.normalize(f["label"], p["company"]))
                asks.setdefault(key, []).append((p["company"], f))
    print("\n######## Questions for the user ########")
    order = {"ask": 0, "confirm": 1, "essay": 2, "consent": 3}
    for n, ((kind, q), items) in enumerate(sorted(asks.items(), key=lambda kv: (order[kv[0][0]], kv[0][1])), 1):
        cos = ", ".join(sorted({c for c, _ in items}))
        f = items[0][1]
        opts = f" | options: {'; '.join(o[:40] for o in f['options'][:8])}" if f["options"] else ""
        sug = f" | suggested: {f['answer']!r}" if f.get("answer") else ""
        print(f"{n:2}. [{kind}] {q[:160]}{opts}{sug}\n      ({cos})")
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        json.dump(plans, open(out_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"\nplan for {len(plans)} job(s): {out_path}")


if __name__ == "__main__":
    main()
