# Swap the resume on a held form for a new tailored copy (pipe into browser-harness). Greenhouse and Ashby.
#   SUB=<tab url substring>  RESUME=<absolute path to the NEW copy's PDF>  [TAKE=1 for another agent's tab]
# Uploads the file (archived + logged in uploads.jsonl like every toolkit upload), then prints the file the form
# shows and the values of the work-authorization / sponsorship / relocation / location answers, so a reset is seen.
# Run toolkit/run/audit.py SUB= afterwards for the essay boxes.
# Never re-render a PDF that is already attached in an open tab. Every change gets a new
# tailored folder (resumes/archive/tailored/<date>-<company>-<what>/), and this script refuses a RESUME whose file
# was already uploaded with different bytes (the archive sha would no longer match what the form holds).
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
import hashlib as _hl
sub = env("SUB", required=True)
pdf = env("RESUME", required=True)
if not os.path.isabs(pdf) or not os.path.exists(pdf):
    raise SystemExit("RESUME must be an existing absolute path: %s" % pdf)
_sha = _hl.sha256(open(pdf, "rb").read()).hexdigest()[:12]
_up = _profile.UPLOADS
_rel = _profile.rel(pdf, _profile.PROFILE)
if os.path.exists(_up):
    for _l in open(_up, encoding="utf-8"):
        try:
            _d = _json.loads(_l)
        except Exception:
            continue
        if _d.get("source") == _rel and _d.get("sha") != _sha:
            raise SystemExit("REFUSED: %s was uploaded before as %s and has been re-rendered since (now %s). "
                             "Put the new version in a new tailored folder." % (_rel, _d.get("sha"), _sha))
attach(sub, take=env("TAKE") == "1")
check_application_policy()
url = page_info()["url"]
print(url)
if "greenhouse" in url:
    load("greenhouse")
    print("upload:", gh_resume(pdf))
elif "ashby" in url:
    load("ashby")
    print("upload:", resume(pdf, force=True))
else:
    raise SystemExit("resume_swap: only Greenhouse and Ashby tabs (url: %s)" % url)
wait(2)
print("shown:", js("""[...document.querySelectorAll('[class*=file],[class*=upload],[id*=resume]')].map(e=>(e.innerText||'').trim())
  .filter(t=>/\\.pdf/i.test(t)&&t.length<120).slice(0,2)"""))
# the pre-submit gate's form reader (handles react-selects, Ashby yes/no buttons, radios): print the answers a swap
# must not disturb
load("gate")
_data = _json.loads(js(GATE_JS) or "{}")
for _qa in _data.get("qa", []):
    if _re.search(r"authori|sponsor|relocat|located|location|export|in-person|on-site|onsite|citizen", _qa.get("q", ""), _re.I):
        print("answer: %s => %s" % (_qa["q"][:70], (_qa.get("a") or "")[:60]))
print("blank required:", _data.get("blank", []))
