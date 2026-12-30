"""Is the profile ready to search? (modes/setup.md -> Setup, Ready to search). No browser, no network.

    python -I -X utf8 toolkit/cli/setup_check.py                              READY, or NOT READY and what is missing
    python -I -X utf8 toolkit/cli/setup_check.py --sign-off "<the user's words>"  record the user's sign-off

Checks: answers.md and form-answers.json exist and hold no Alex Rivera sample values; form-answers.json parses, its
rule and EEO patterns compile (form_rules.load_rules), and its address has city, state, state_name and country; at
least one track has its resume .md and the rendered PDF next to it; at least one experience file (a role file,
education.md or projects/<slug>.md) has a `confirmed: user, <date>` line; and setup.json holds the user's sign-off.
WARN lines (not blocking): no citizenship or no sponsorship answer in form-answers.json.

--sign-off writes setup.json ({"signed_off": "user, <today>", "user_words": "<their words, verbatim>"}) only on the
user's own yes to the sign-off checklist, and only when everything else is ready. It prints file names and keys, never
profile values. Exit 0 when ready (or signed off), 1 otherwise.
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile  # noqa: E402
import submit_policy  # noqa: E402


def problems(signoff=True):
    out = _profile.setup_missing(signoff=signoff)
    if _profile.FORM_ANSWERS.is_file() and not any(p.startswith("form-answers.json does not parse") for p in out):
        import form_rules
        try:
            form_rules.load_rules()
        except Exception as e:  # noqa: BLE001  (a bad regex or a control character: say which, never a traceback)
            out.append(f"form-answers.json rule or EEO pattern fails to load: {e}")
    return out


def warnings():
    if not _profile.FORM_ANSWERS.is_file():
        return []
    try:
        _profile.form_answers()
    except ValueError:
        return []
    out = []
    if _profile.yes_no("Are you a US citizen?") is None:
        out.append("no U.S. citizenship answer in form-answers.json rules (ask the user; citizen-only postings read it)")
    if _profile.needs_sponsorship() is None:
        out.append("no sponsorship answer in form-answers.json rules (ask the user)")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sign-off", metavar="WORDS", help="the user's own words approving the setup checklist")
    a = ap.parse_args(argv)
    if hold := submit_policy.hold_all_status():
        print(hold)
    if a.sign_off is not None:
        words = a.sign_off.strip()
        if not words:
            print("REFUSED: --sign-off needs the user's own words")
            return 1
        missing = problems(signoff=False)
        if missing:
            print("REFUSED: not ready to sign off")
            for p in missing:
                print("  - " + p)
            return 1
        record = {"signed_off": "user, " + datetime.date.today().isoformat(), "user_words": words}
        _profile.SETUP.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(f"SIGNED OFF: wrote signed_off and user_words to {_profile.SETUP}")
        return 0
    missing = problems()
    for w in warnings():
        print("WARN " + w)
    if missing:
        print("NOT READY")
        for p in missing:
            print("  - " + p)
        return 1
    print("READY (signed off %s)" % _profile.setup_signoff()["signed_off"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
