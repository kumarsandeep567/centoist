# LinkedIn step runner (pipe into browser-harness; parent only, serial).
#   WORK=<dir> STEP=search [WINDOW=r3600]   search_cards(search_queries) -> WORK/cards.json (known ids skipped); then run
#                                            toolkit/cli/li_prefilter.py WORK/cards.json WORK/keep.json --max 30
#   WORK=<dir> STEP=jds [KEEP=keep.json] [OUT=jds.json]   fetch_jds(WORK/KEEP) -> WORK/OUT; print the failed ids
#                                            (a second pass with KEEP=<file of failed ids> may recover missing results)
#   WORK=<dir> STEP=jds IDS=<job id>[,..]  one-off postings (a link the user shared): writes WORK/keep.json and,
#                                            when WORK/cards.json is missing, a minimal cards.json from the job pages,
#                                            so toolkit/cli/write_jobs.py and scripts/posted.py run unchanged
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
_profile.linkedin_consent()
load("linkedin")
W = env("WORK", required=True)
JOBS = os.path.join(os.path.dirname(TOOLKIT), "jobs")
step = env("STEP", "search")
if step == "search":
    search_cards([(q, 0) for q in li_queries()], W + "/cards.json", known=known_ids(JOBS), window=env("WINDOW", "r3600"))
elif step == "jds":
    ids = [i.strip() for i in env("IDS", "").split(",") if i.strip()]
    keep_path = os.path.join(W, env("KEEP", "keep.json"))
    if ids:
        _json.dump(ids, open(keep_path, "w", encoding="utf-8"))
    k = _json.load(open(keep_path, encoding="utf-8"))
    out = os.path.join(W, env("OUT", "jds.json"))
    fetch_jds(k if isinstance(k, list) else list(k), out)
    got = _json.load(open(out, encoding="utf-8"))
    failed = [i for i, v in got.items() if v.get("error")]
    print("fetched %d, failed %d%s" % (len(got) - len(failed), len(failed), (": " + ",".join(failed)) if failed else ""))
    cards = os.path.join(W, "cards.json")
    if ids and not os.path.exists(cards):
        c = {}
        for i in ids:
            v = got.get(i) or {}
            head = [l.strip() for l in (v.get("head") or "").split("\n") if l.strip()]
            title = (v.get("title") or "").split(" | ")
            c[i] = {"q": "user link", "lines": [title[0] if title else ""] + (title[1:2] if len(title) > 1 else []) + head[2:5],
                    "seen_at": v.get("seen_at")}
        _json.dump(c, open(cards, "w", encoding="utf-8"), indent=1)
        print("wrote minimal", cards)
else:
    raise SystemExit("STEP=search | jds")
