"""Check claimable-view.md in the experience bank, the filtered bank view that scorers and outside labelers read.

    python -I -X utf8 toolkit/cli/bank_view_check.py            # exit 1 on a forbidden term or a stale view
    python -I -X utf8 toolkit/cli/bank_view_check.py --stamp    # after regenerating the view: record the sources' hash

The view leaves out what a scorer must not use (strip restricted facts in code, not only in the prompt): client names,
internal code names, restricted tools, dev / test-only numbers, and contact details. Custom forbidden regex patterns
can be configured under `"bank_view_forbidden"` in `profile/settings.json` (`{"label": "regex", ...}`). This check
fails when a forbidden pattern appears in the view, or when a source file changed after the view's `source-hash:` was
stamped (regenerate the view from the sources, then --stamp).
"""
import hashlib
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import profile as _profile

BANK = _profile.EXPERIENCE
VIEW = BANK / "claimable-view.md"

_BASE_FORBIDDEN = {
    "contact details": r"[\w.+-]+@[\w-]+\.[\w.]+|\(?\b\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b|linkedin\.com/in/",
}


def _load_forbidden():
    # Optional key in profile/settings.json:
    #   "bank_view_forbidden": {"client / code names": "regex1|regex2", "dev numbers": "\\b4 ?ms\\b"}
    out = dict(_BASE_FORBIDDEN)
    p = _profile.PROFILE / "settings.json"
    if p.is_file():
        extra = json.loads(p.read_text(encoding="utf-8")).get("bank_view_forbidden") or {}
        if isinstance(extra, dict):
            out.update({str(k): str(v) for k, v in extra.items() if v})
    return out


FORBIDDEN = _load_forbidden()


def source_hash():
    h = hashlib.sha256()
    for p in sorted(BANK.rglob("*.md")):
        if p == VIEW:
            continue
        h.update(p.relative_to(BANK).as_posix().encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def problems(text, current):
    out = []
    for what, rx in FORBIDDEN.items():
        for m in re.finditer(rx, text, re.I):
            line = text.count("\n", 0, m.start()) + 1
            out.append(f"line {line}: {what}: {m.group(0)!r}")
    m = re.search(r"^source-hash: (\S+)", text, re.M)
    if not m:
        out.append("no source-hash: line")
    elif m.group(1) != current:
        out.append(f"stale: view built from {m.group(1)}, sources are now {current} (regenerate, then --stamp)")
    return out


def main(argv):
    text = _profile.require(VIEW).read_text(encoding="utf-8")
    cur = source_hash()
    if "--stamp" in argv:
        text = re.sub(r"^source-hash: \S+", f"source-hash: {cur}", text, count=1, flags=re.M)
        VIEW.write_text(text, encoding="utf-8", newline="\n")
    bad = problems(text, cur)
    for b in bad:
        print("FAIL", b)
    if not bad:
        print(f"OK {VIEW.name}: no forbidden terms; sources {cur}; {len(text):,} chars")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
