"""Cover letter for a file-upload field: job-file draft -> one-page PDF, rendered by headless Edge or Chrome. No browser session,
no reportlab (the venv has none).

    python -I -X utf8 toolkit/cli/cover_letter_pdf.py jobs/FILE.md [--block version3] [--text letter.txt]

Takes the letter from the job file's '## Essay drafts': a fenced block ```<name> ... ``` (--block picks one; default the
last fenced block), else --text. Writes
    resumes/archive/cover-letters/<file date>-<company slug>/Cover-Letter.pdf
in the local profile and prints the absolute path to pass to upload_file. Attach from that path and do not move or
delete it before the form is submitted: the browser reads the file at submit time (moving the PDF
after attaching turns Submit into Edge's ERR_FILE_NOT_FOUND page). Never write it into resumes/<track>/: the newest
PDF there becomes that track's resume. The upload is logged in uploads.jsonl like a resume, so pass
`--resume <track PDF>` to set_status.py ... submitted.

The renderer (browser()) is Microsoft Edge, else Google Chrome or Chromium, found in the usual install paths on
Windows, macOS and Linux and then on PATH; CENTOIST_BROWSER names the executable to use instead. It runs with its own
throwaway --user-data-dir in the temp folder (never the job-search profile), headless, for printing only.
"""
import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import profile as _profile
import jobfiles
# No city by default: --city adds one when the form's location should show.
# Header contact details: profile/settings.json "cover_letter_contact" (["Full Name", "email · phone · url"]) when
# set, else form-answers.json "profile" (full_name, email, phone, linkedin, website).
def _bare_url(u):
    return re.sub(r"^https?://(www\.)?", "", str(u or "").strip()).rstrip("/")


def _contact(data=None, override=None):
    c = _profile.setting("cover_letter_contact") if override is None else override
    if isinstance(c, list) and len(c) == 2 and all(c):
        return html.escape(str(c[0])), html.escape(str(c[1]))
    data = _profile.form_answers() if data is None else data
    p = data.get("profile") or data.get("personal") or {}
    name = (p.get("full_name") or p.get("name") or f"{p.get('first_name', '')} {p.get('last_name', '')}").strip()
    parts = [p.get("email"), p.get("phone"), _bare_url(p.get("linkedin")), _bare_url(p.get("website"))]
    parts = [html.escape(str(x).strip()) for x in parts if x and str(x).strip()]
    if not name:
        raise SystemExit("cover_letter_pdf: set profile.full_name (or first_name / last_name) in form-answers.json, "
                         "or cover_letter_contact in settings.json")
    return html.escape(name), " &middot; ".join(parts)


CSS = ("@page{size:Letter;margin:1in}body{font-family:Calibri,Arial,sans-serif;font-size:11pt;line-height:1.4;"
       "color:#111}.h{margin-bottom:22px;font-size:10.5pt}.h b{font-size:14pt}p{margin:0 0 11px}")


BROWSER_ENV = "CENTOIST_BROWSER"


def browser_candidates(platform=None, env=None):
    """(install paths, PATH names) to try for a Chromium browser, Edge first, then Chrome, then Chromium."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    if platform.startswith("win"):
        roots = [env.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432", "LOCALAPPDATA") if env.get(k)]
        rels = [("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe"),
                ("Chromium", "Application", "chrome.exe")]
        return [os.path.join(r, *rel) for rel in rels for r in roots], ["msedge", "chrome", "chromium"]
    if platform == "darwin":
        apps = ["Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "Google Chrome.app/Contents/MacOS/Google Chrome",
                "Chromium.app/Contents/MacOS/Chromium"]
        home = env.get("HOME") or os.path.expanduser("~")
        return ([p for a in apps for p in ("/Applications/" + a, home + "/Applications/" + a)],
                ["microsoft-edge", "google-chrome", "chromium"])
    return (["/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable", "/opt/microsoft/msedge/msedge",
             "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/opt/google/chrome/chrome",
             "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium"],
            ["microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chromium",
             "chromium-browser"])


def browser(platform=None, env=None, exists=os.path.isfile, which=shutil.which):
    """The browser executable for headless PDF printing: CENTOIST_BROWSER, else Edge / Chrome / Chromium in the
    platform's install paths, else on PATH. Exits with what to set when none is found."""
    env = os.environ if env is None else env
    forced = (env.get(BROWSER_ENV) or "").strip().strip('"')
    if forced:
        if exists(forced):
            return forced
        found = which(forced)
        if found:
            return found
        raise SystemExit("%s=%s: no such executable" % (BROWSER_ENV, forced))
    paths, names = browser_candidates(platform, env)
    for p in paths:
        if exists(p):
            return p
    for n in names:
        found = which(n)
        if found:
            return found
    raise SystemExit("No Microsoft Edge, Google Chrome or Chromium found for headless PDF rendering. Install one, or set "
                     "%s to the browser executable." % BROWSER_ENV)


edge = browser   # older name, kept for callers


# Edge 159 (MicrosoftEdge/WebView2Feedback#5722 / #5794, microsoft/playwright#43036): every launch with a fresh, empty
# --user-data-dir runs a Windows blank-password probe that logs one failed interactive logon (4625, 0xC000006A);
# repeated renders can trip Windows account lockout policy. The feature
# flag stops the probe; the seeded Local State says "password checked, not blank" in case the flag is renamed.
NO_PASSWORD_PROBE = "--disable-features=AutofillAiWalletPrivatePasses"
_FILETIME_EPOCH_OFFSET = 11644473600  # seconds from 1601-01-01 (Windows FILETIME epoch) to 1970-01-01


def seed_profile(user_data_dir):
    """Write <user_data_dir>/Local State with the password-manager OS-password prefs already set, so a fresh profile
    has nothing to probe. Keeps any Local State already there."""
    import json
    os.makedirs(user_data_dir, exist_ok=True)
    path = os.path.join(user_data_dir, "Local State")
    if os.path.exists(path):
        return path
    now_us = int((time.time() + _FILETIME_EPOCH_OFFSET) * 1_000_000)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"password_manager": {"os_password_blank": False, "os_password_last_changed": str(now_us)}}, f)
    return path


def headless_pdf_args(user_data_dir, out, page):
    """The headless browser command line that prints `page` (an HTML file) to `out`, with the Edge lockout fix applied:
    one place for resume_pdf.py and this script. Seeds the profile's Local State before returning."""
    seed_profile(user_data_dir)
    return [browser(), "--headless=new", "--disable-gpu", NO_PASSWORD_PROBE, "--user-data-dir=" + user_data_dir,
            "--no-pdf-header-footer", "--print-to-pdf=" + out, "file:///" + page.replace("\\", "/")]


def letter_from(jobfile, block):
    # only inside our ## Essay drafts section (#7): never a fenced block in the posting, in Why it matched / Gaps
    # (triage text) or anywhere else; no section, no letter
    with open(jobfile, encoding="utf-8") as f:
        sec = jobfiles.section(f.read(), "Essay drafts") or ""
    blocks = re.findall(r"```([\w-]*)\n(.*?)```", sec, re.S)
    if not blocks:
        raise SystemExit("no fenced letter block under ## Essay drafts; pass --text")
    if block:
        hit = [b for name, b in blocks if name == block]
        if not hit:
            raise SystemExit("no ```%s block (have: %s)" % (block, [n for n, _ in blocks]))
        return hit[0]
    return blocks[-1][1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jobfile")
    ap.add_argument("--block")
    ap.add_argument("--text")
    ap.add_argument("--name", default="Cover-Letter.pdf")
    ap.add_argument("--city", help="city to show in the header (the form's location answer); omitted by default")
    a = ap.parse_args()
    body = open(a.text, encoding="utf-8").read() if a.text else letter_from(a.jobfile, a.block)
    paras = [p.strip() for p in body.strip().split("\n\n") if p.strip()]
    name, info = _contact()
    doc = ('<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body>'
           '<div class="h"><b>%s</b><br>%s</div>%s</body></html>') % (
        CSS, name, (html.escape(a.city) + " &middot; " if a.city else "") + info, "".join("<p>%s</p>" % html.escape(p).replace("\n", "<br>") for p in paras))
    base = os.path.basename(a.jobfile)
    m = re.match(r"(\d{4}-\d{2}-\d{2})-(.+?)\.md$", base)
    folder = "%s-%s" % (m.group(1), m.group(2)[:40]) if m else os.path.splitext(base)[0]
    out_dir = _profile.COVER_LETTERS / folder
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, a.name)
    tmp = tempfile.mkdtemp(prefix="cover-letter-")
    page = os.path.join(tmp, "letter.html")
    open(page, "w", encoding="utf-8").write(doc)
    subprocess.run(headless_pdf_args(os.path.join(tmp, "edge"), out, page),
                   check=False, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # msedge.exe can hand off to a child process and return before the PDF exists: wait for a stable file
    last = -1
    for _ in range(60):
        size = os.path.getsize(out) if os.path.exists(out) else -1
        if size > 2000 and size == last:
            break
        last = size
        time.sleep(1)
    if not os.path.exists(out) or os.path.getsize(out) < 2000:
        raise SystemExit("PDF not written: " + out)
    words = len(body.split())
    print("%s  (%d words, %d bytes)" % (out.replace("\\", "/"), words, os.path.getsize(out)))


if __name__ == "__main__":
    sys.exit(main())
