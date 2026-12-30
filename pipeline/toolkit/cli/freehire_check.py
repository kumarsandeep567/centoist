"""Is a posting really new? Look its ATS url up on freehire.me and print when freehire first saw it. No browser.

    python -I -X utf8 toolkit/cli/freehire_check.py URL [URL ...]

Use for LinkedIn finds before spending an application: pass the posting's apply_url (freehire cannot resolve
linkedin.com urls). first_seen is when freehire first crawled it, which a repost cannot reset; reality is
fresh / stale / likely-evergreen with the repost count. "not carried" means freehire has no record.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0"}
API = "https://freehire.me/api/v1"


def get(path):
    return json.load(net_guard.urlopen(urllib.request.Request(API + path, headers=UA), timeout=30))


for url in sys.argv[1:]:
    try:
        hit = get("/jobs/find?url=" + urllib.parse.quote(url, safe=""))["data"]
        if not hit:
            print(f"not carried  {url}")
            continue
        j = get("/jobs/" + hit["public_slug"])["data"]
        r = j.get("reality") or {}
        print(f"{r.get('class')}, {r.get('age_days')}d old, reposts {r.get('repost_count')}, first seen {(j.get('created_at') or '')[:10]}, "
              f"source posted {(j.get('posted_at') or '')[:10]}{', CLOSED' if j.get('closed_at') else ''}  {url}")
    except Exception as e:
        print(f"error {e}  {url}")
