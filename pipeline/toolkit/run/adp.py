# ADP myjobs step runner (pipe into browser-harness).
#   STEP=page    [SUB=myjobs.adp.com/<co>] [FROM=<text>] [N=3000]: step list + page text from FROM, visible form groups
#   STEP=resume  TRACK=<name>: Documents step: upload into the shadow #Select_a_file dialog and Save
#   STEP=expand  ITEM="Employer 2": open a collapsed Employment / Education entry, then list its groups
#   STEP=fill    PICKS='[["00000001_1","Previous",null],["00000002_1","United States","United"]]'
#                TEXTS='[["00000003_1","<employer>"]]' SHOW=00000001_1,00000002_1: dropdowns (option, filter text),
#                text / textarea groups by data-name, then print the displayed values
#   STEP=click   BTN=Next|Previous|Save: deep sdf-button by text
#   STEP=wotc    : on tcs.adp.com, Opt Out + confirm; prints the remaining required fields (age / SSN = the user's)
# Sign-in, the Electronic Signature consent and the eSignature page are the user's.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("adp")
step = env("STEP", "page")
attach("tcs.adp.com" if step == "wotc" else env("SUB", "myjobs.adp.com"))

if step in ("resume", "fill", "click"):
    check_application_policy()
if step == "page":
    t = js("document.body.innerText") or ""
    i = t.find(env("FROM", "")) if env("FROM") else 0
    print(_re.sub(r"\n\s*\n+", "\n", t[max(i, 0):max(i, 0) + int(env("N", "3000"))]))
    for g in adp_groups():
        print("GROUP", g)
elif step == "resume":
    print("resume:", adp_resume(track_pdf(env("TRACK", required=True))))
elif step == "expand":
    print("expanded:", adp_expand(env("ITEM", required=True)))
    for g in adp_groups():
        print("GROUP", g)
elif step == "fill":
    for g, text, filt in _json.loads(env("PICKS", "[]")):
        print(g, "->", adp_pick(g, text, filt))
    for g, v in _json.loads(env("TEXTS", "[]")):
        print(g, "=", (adp_text(g, v) or "")[:80])
    for g in [x for x in env("SHOW", "").split(",") if x]:
        print(g, "shows:", (adp_shows(g) or "")[:80])
elif step == "click":
    if env("BTN", "Next").lower() == "next" and _re.search(r"e-?sign|electronic signature", page_text(), _re.I):
        raise SystemExit("REFUSED: the user completes the electronic signature page")
    check_click(env("BTN", "Next"))
    print("clicked:", adp_click(env("BTN", "Next")))
elif step == "wotc":
    print("left for the user:", wotc_opt_out())
