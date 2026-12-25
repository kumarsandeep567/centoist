"""Workable application form questions, no browser.

    python -I -X utf8 toolkit/cli/workable_form.py <shortcode> [jobs/FILE.md ...]

Takes a shortcode (apply.workable.com/j/<shortcode> or .../{co}/j/<shortcode>/) or job files whose url / apply_url
holds one, and prints every section's fields from `apply.workable.com/api/v1/jobs/<shortcode>/form`: id, required,
type, label, options. Required `cover_letter` / `paragraph` questions are essay drafts (hold for review); booleans are
Yes/No radios on the form (claude-operations.md -> Workable). A 404 means the posting is gone.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def shortcode(arg):
    if re.fullmatch(r"[0-9A-F]{8,12}", arg):
        return arg
    text = open(arg, encoding="utf-8").read() if os.path.exists(arg) else arg
    m = re.search(r"apply\.workable\.com/(?:[\w-]+/)?j/([0-9A-F]{8,12})", text)
    return m.group(1) if m else None


def main(args):
    for a in args:
        sc = shortcode(a)
        if not sc:
            print("?? no Workable shortcode in", a)
            continue
        try:
            secs = json.load(urllib.request.urlopen(urllib.request.Request(
                "https://apply.workable.com/api/v1/jobs/%s/form" % sc, headers=UA), timeout=30))
        except urllib.error.HTTPError as e:
            print("%s GONE or blocked (HTTP %s)  %s" % (sc, e.code, a))
            continue
        print("== %s  %s" % (sc, a if a != sc else ""))
        essays = 0
        for s in secs:
            for f in s.get("fields", []):
                kind = f.get("type")
                opts = [o.get("name") or o.get("body") for o in f.get("options") or []]
                if f.get("required") and kind == "paragraph":
                    essays += 1
                print("  %-14s %-5s %-9s %s%s" % (f.get("id"), "req" if f.get("required") else "opt", kind,
                                                  re.sub(r"\s+", " ", f.get("label") or "")[:200],
                                                  "  %s" % opts if opts else ""))
                for g in f.get("fields") or []:
                    print("      %-10s %-5s %-9s %s" % (g.get("id"), "req" if g.get("required") else "opt",
                                                       g.get("type"), g.get("label")))
        print("  -> %d required paragraph answers%s" % (essays, " (essay hold)" if essays else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
