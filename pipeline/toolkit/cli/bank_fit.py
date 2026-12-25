"""Compute bank fit from the structured output of prompts/bank_fit.md.

    python -I -X utf8 toolkit/cli/bank_fit.py score OUT.json [OUT2.json ...] [--json SCORED.json]

The model returns structure and code computes the number,
so the scale cannot drift between runs and the rules stay visible. The formula should stay fixed across compared runs;
change it only in a commit of its own, and check a change on held-out JDs, not on the ones that prompted it.

Formula:
- coverage = weighted mean over the JD's requirements. Weights: core 3, must 2, nice 1. Values: strong 1,
  transfer 1 (transferable skills count), partial 0.5, skills 0.25,
  none 0. A strong / transfer / partial claim must cite a bullet the page selection kept; otherwise it drops to
  `skills` (when it cites the Skills line) or `none`, and the drop is reported.
- fit = 1 + 9 * coverage, then gate adjustments:
  - Years, when the gate gives both numbers: gap = years_required - years_candidate; up to 0.5 no change, up to 1.5
    a dip of 1, more a cap of 4. Without numbers: unmet caps at 4, unclear dips 1.
  - Caps: level unmet 3; eligibility unmet 3; the specialty gate 4; degree unmet 4; more than half of the core
    requirements with no coverage 4.
  - Transfer dip: 1, once per JD, when any core or must requirement is covered only by
    `transfer` (the JD stresses a tool the record has only a neighbour of); nice rows never dip.
  - Dips: each core requirement with no coverage 1.5 (when the cap above does not apply); level unclear 2;
    language unmet 2 when stressed, else 1; language unclear 0.5; degree unclear 0.5; other unmet 1.
  - Dips apply first, then caps. The result is rounded half up and clamped to 1-10.
  - The degree gate handles degree requirements separately from bullet coverage.
  - One penalty per gap: a core row with no coverage that names the same tool as an unmet / unclear
    language gate takes the larger of the two dips (language 2 / 1 / 0.5 vs core-none 1.5), not both.
    The row still counts toward the more-than-half-of-core-uncovered cap.
- Caveat: a fit of 9-10 carries a CAVEAT note when the JD gives little to miss: 5 or fewer specific
  requirement rows once degree rows and rows that restate a gate ('1+ years ...', 'any programming language') are left
  out (thin), or 3 or fewer named skills from resume_eval.SKILLS across the rows (generic). It never changes the score.
- bucket (the labelers' scale): 0 for fit 1-3, 1 for 4-5, 2 for 6-7, 3 for 8-10.
- Diagnostic blend: mean of fit and adjusted holistic score, rounded half up.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile

W = {"core": 3, "must": 2, "nice": 1}
V = {"strong": 1.0, "transfer": 1.0, "partial": 0.5, "skills": 0.25, "none": 0.0}
CAP_UNMET = {"level": 3, "eligibility": 3, "specialty": 4, "years": 4, "degree": 4}
DIP_UNMET = {"other": 1}
DIP_UNCLEAR = {"language": 0.5, "years": 1, "degree": 0.5, "level": 2}
# a requirement row that is only a degree line: judged by the degree gate, never by coverage
# "Master the core skills ..." and "a high degree of ownership" are not degree lines
DEGREE_ROW = re.compile(r"\b(bachelor'?s?|masters?'?s?\s+degree|master'?s\b|masters\s+(in|of)\b|master\s+of\s+(science|engineering|arts)"
                        r"|ph\.?\s?d\b|doctorate|bs/ms|ms/phd|b\.?s\.?/m\.?s\.?)"
                        r"|\bdegree\b(?!\s+of\b)", re.I)
_STOP = {"experience", "years", "year", "using", "with", "and", "or", "the", "in", "of", "for", "developing",
         "development", "develop", "web", "applications", "application", "including", "software", "strong",
         "proficiency", "proficient", "required", "requirement", "knowledge", "skills", "plus", "minimum",
         "working", "build", "building", "production", "code", "systems", "engineering", "services"}


def _tokens(text):
    """Tool-like words of a line ('.NET', 'C#', 'Kotlin'), lower-cased, stopwords dropped."""
    return {t.lower().strip(".,;:()") for t in re.findall(r"[.A-Za-z][A-Za-z0-9+#./-]*", text or "")} - _STOP - {""}


def _same_gap(req_text, gate_quote):
    a, b = _tokens(req_text), _tokens(gate_quote)
    return bool({t for t in a & b if len(t) >= 2})


YEARS_ROW = re.compile(r"\b\d+\s*\+?\s*(years?|yrs)\b", re.I)
THIN_ROWS, GENERIC_SKILLS = 5, 3


def _restates_gate(text, gates):
    if YEARS_ROW.search(text or ""):
        return True
    a = _tokens(text)
    for g in gates or []:
        b = _tokens(g.get("quote", ""))
        if a and b and len(a & b) / len(a | b) >= 0.6:
            return True
    return False


def _named_skills(texts):
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:   # python -I leaves the script's folder off sys.path
        sys.path.insert(0, here)
    try:
        import resume_eval   # the keyword lexicon; optional so the scorer still runs without it
    except Exception:
        return None
    t = " ".join(texts)
    return {n for n, rx in resume_eval.SKILLS if rx.search(t)}


def jd_caveat(obj, kept_rows):
    """Why a high fit may say more about the JD than the match (thin / generic), or None."""
    gates = obj.get("gates") or []
    specific = [r for r in kept_rows if not _restates_gate(r.get("req", ""), gates)]
    why = []
    if len(specific) <= THIN_ROWS:
        why.append(f"thin JD: {len(specific)} specific requirement rows ({len(kept_rows) - len(specific)} more only restate a gate)")
    named = _named_skills([r.get("req", "") for r in kept_rows])
    if named is not None and len(named) <= GENERIC_SKILLS:
        why.append(f"generic JD: {len(named)} named skills" + (f" ({', '.join(sorted(named))})" if named else ""))
    return "; ".join(why) or None


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def role_of(item):
    m = re.match(r"R(\d+)(?:\b|-)", str(item), re.I)
    return f"role{m.group(1)}" if m else None


def selection_problems(sel):
    out = []
    sel = sel or {}
    floors = _profile.setting("resume_rules", {}).get("bullet_floors") or []
    for n, (_, name, minimum) in enumerate(floors, 1):
        count = len(sel.get(f"role{n}") or [])
        if count < minimum:
            out.append(f"role{n} ({name}): {count} bullets (minimum {minimum})")
    for role, ids in sel.items():
        if not re.fullmatch(r"role\d+", role):
            continue
        wrong = [i for i in ids or [] if role_of(i) != role]
        if wrong:
            out.append(f"{role}: ids from another role {wrong}")
    return out


def bucket(fit):
    return 0 if fit <= 3 else 1 if fit <= 5 else 2 if fit <= 7 else 3


def score(obj):
    sel = obj.get("selected") or {}
    kept = {str(i).upper() for r in sel if re.fullmatch(r"role\d+", r) for i in (sel[r] or [])}
    has_skills = bool(obj.get("skills"))
    reqs = obj.get("requirements") or []
    num = den = 0.0
    dropped, notes = [], []
    core_rows = core_none = 0
    stressed_transfer = []
    core_none_rows = []
    kept_rows = []
    for r in reqs:
        tag = r.get("tag", "must")
        if DEGREE_ROW.search(r.get("req", "")) and len(_tokens(DEGREE_ROW.sub("", r.get("req", "")))) <= 6 and tag != "core":
            notes.append(f"degree row left to the degree gate: {r.get('req', '')[:40]!r}")
            continue
        kept_rows.append(r)
        cov = r.get("coverage", "none")
        cov = cov if cov in V else "none"
        ids = [str(i).upper() for i in (r.get("ids") or [])]
        if cov in ("strong", "transfer", "partial") and not any(i in kept for i in ids):
            new = "skills" if ("SKILLS" in ids and has_skills) else "none"
            dropped.append(f"{r.get('req', '')[:50]!r}: {cov} -> {new} (cites {ids or 'nothing'}, not selected)")
            cov = new
        if cov == "transfer" and tag in ("core", "must"):
            stressed_transfer.append(r.get("req", "")[:40])
        w = W.get(tag, 2)
        num += w * V[cov]
        den += w
        if tag == "core":
            core_rows += 1
            core_none += cov == "none"
            if cov == "none":
                core_none_rows.append(r.get("req", ""))
    coverage = num / den if den else 0.0
    fit = 1 + 9 * coverage
    caps = []
    lang_dips = []   # (gate quote, dip already taken) for unmet / unclear language gates
    if stressed_transfer:
        fit -= 1
        notes.append(f"transfer on {len(stressed_transfer)} required row(s) -1")
    for g in obj.get("gates") or []:
        t, st = g.get("type", "other"), g.get("status", "met")
        need, have = _num(g.get("years_required")), _num(g.get("years_candidate"))
        if t == "years" and need is not None and have is not None:
            gap = need - have
            if gap > 1.5:
                caps.append((4, f"years short by {gap:.1f}"))
            elif gap > 0.5:
                fit -= 1
                notes.append(f"years short by {gap:.1f} -1")
            continue
        if st == "unmet":
            if t in CAP_UNMET:
                caps.append((CAP_UNMET[t], f"{t} unmet"))
            elif t == "language":
                d = 2 if g.get("stressed") else 1
                fit -= d
                notes.append(f"language unmet -{d}")
                lang_dips.append((g.get("quote", ""), d))
            else:
                d = DIP_UNMET.get(t, 1)
                fit -= d
                notes.append(f"{t} unmet -{d}")
        elif st == "unclear" and t in DIP_UNCLEAR:
            fit -= DIP_UNCLEAR[t]
            notes.append(f"{t} unclear -{DIP_UNCLEAR[t]}")
            if t == "language":
                lang_dips.append((g.get("quote", ""), DIP_UNCLEAR[t]))
    sg = obj.get("specialty_gate") or {}
    if sg.get("applies"):
        caps.append((4, f"specialty gate: {sg.get('specialty', '')}"))
    if core_rows and core_none > core_rows / 2:
        caps.append((4, f"{core_none} of {core_rows} core requirements have no coverage"))
    elif core_none:
        d = 0.0
        for row in core_none_rows:
            took = max((ld for q, ld in lang_dips if _same_gap(row, q)), default=None)
            d += 1.5 if took is None else max(0.0, 1.5 - took)   # the larger of the two dips, not both
        shared = sum(any(_same_gap(row, q) for q, _ in lang_dips) for row in core_none_rows)
        if d:
            fit -= d
        notes.append(f"{core_none} core requirement(s) with no coverage -{d:g}"
                     + (f" ({shared} already dipped as an unmet language gate)" if shared else ""))
    for cap, why in caps:
        if fit > cap:
            fit = cap
            notes.append(f"cap {cap}: {why}")
    fit = max(1, min(10, math.floor(fit + 0.5)))
    caveat = jd_caveat(obj, kept_rows) if fit >= 9 else None
    if caveat:
        notes.append(f"CAVEAT {caveat}: little to miss, so read holistic beside the fit")
    hol = _num(obj.get("holistic"))
    blend = max(1, min(10, math.floor((fit + hol + 1) / 2 + 0.5))) if hol is not None else fit
    return {
        "id": obj.get("id"),
        "fit": fit,
        "bucket": bucket(fit),
        "coverage": round(coverage, 3),
        "track": obj.get("track"),
        "holistic": obj.get("holistic"),
        "blend": blend,
        "notes": notes,
        "caveat": caveat,
        "dropped": dropped,
        "problems": selection_problems(sel) + ([] if reqs else ["no requirements"]),
    }


def main(argv):
    out_path = None
    if "--json" in argv:
        i = argv.index("--json")
        out_path = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if not argv or argv[0] != "score" or len(argv) < 2:
        print(__doc__)
        return 2
    rows = []
    for p in argv[1:]:
        with open(p, encoding="utf-8") as f:
            rows += [score(o) for o in json.load(f)]
    for r in rows:
        flags = "; ".join(r["notes"] + [f"DROP {d}" for d in r["dropped"]] + [f"PAGE {p}" for p in r["problems"]])
        print(f"{r['id']}\tfit {r['fit']}\tbucket {r['bucket']}\tcov {r['coverage']:.2f}\tholistic {r['holistic']}	blend {r['blend']}"
              f"\t{r['track']}\t{flags}")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
