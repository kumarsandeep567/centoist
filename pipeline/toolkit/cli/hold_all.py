"""Turn the private profile's persistent hold-all switch on or off, or show effective status."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import submit_policy  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("on", "off", "status"))
    ap.add_argument("--words", help="optional words to record when turning hold-all on")
    a = ap.parse_args()
    if a.words is not None and a.action != "on":
        ap.error("--words is only for on")
    if a.action != "status":
        try:
            submit_policy.set_hold_all(a.action == "on", a.words)
        except OSError as e:
            raise SystemExit(f"Could not turn hold-all {a.action}: {e}")
    print(submit_policy.hold_all_status() or "hold-all is off.")


if __name__ == "__main__":
    main()
