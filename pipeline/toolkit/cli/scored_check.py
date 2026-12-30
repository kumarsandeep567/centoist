"""Check a triage scored file (.py or .json) the way the parent will read it, without running it (Centoist #4).

    python -I -X utf8 toolkit/cli/scored_check.py PATH [--var J|B]

The triage subagent's self-check: it parses the file with toolkit/scored_io.py (data only, schema-checked) and prints
the variable and its row count, or the first problem and exit status 2. It never executes the file.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scored_io  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--var", choices=("J", "B"), help="J = LinkedIn rows, B = board rows (default: the one the file defines)")
    a = ap.parse_args(argv)
    try:
        var = a.var
        if not var:
            if a.path.lower().endswith(".json"):
                raise scored_io.ScoredFileError("%s: pass --var J or --var B for a JSON file" % a.path)
            present = [k for k in ("J", "B") if k in scored_io.load_all(a.path)]
            if len(present) != 1:
                raise scored_io.ScoredFileError("%s defines %s; pass --var J or --var B" % (
                    a.path, " and ".join(present) if present else "neither J nor B"))
            var = present[0]
        rows = scored_io.load(a.path, var)
    except (scored_io.ScoredFileError, OSError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2
    print("OK %s: %d rows" % (var, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
