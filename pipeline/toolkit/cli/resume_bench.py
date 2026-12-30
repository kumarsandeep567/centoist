"""Set up a blind benchmark of a track resume restyle or trim: current vs candidate.

    python -I -X utf8 toolkit/cli/resume_bench.py OUT_DIR --jds PRIOR_EVAL/side/jds --current PDF --candidate PDF [--seed N]

Writes OUT_DIR/side/ (resume-A.txt, resume-B.txt as an ATS extracts them, jds/ copied from an earlier eval so the
comparison runs on the same blind JD set, results/) and OUT_DIR/visual/ (resume-J.pdf, resume-K.pdf, results/), plus
side-key.json / visual-key.json that say which label is which. The labels are shuffled per side, so the side-by-side
and the visual reviewer never see the same letter for the same version. Never show a key file to a reviewer.

Then, per resumes/STYLE.md -> Changing a track base (any restyle of a track resume is benchmarked before it replaces the current one):
  1. one fresh subagent: prompts/resume_pick.md in its two-version form on side/ (it writes side/results/pick.json);
  2. one fresh subagent: prompts/resume_visual.md on visual/ (visual/results/review.md);
  3. join with the keys and write OUT_DIR/SUMMARY.md. Adopt only if the candidate at least ties on fit.
resume-evals/ is never committed.
"""
import argparse
import json
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import resume_eval as rev  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--jds", required=True, help="an earlier eval's side/jds folder (same blind JD set)")
    ap.add_argument("--current", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--labels", nargs=2, default=["current", "candidate"], help="names written to the key files")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--force", action="store_true", help="replace an existing OUT_DIR")
    a = ap.parse_args()
    if os.path.exists(a.out):
        if not a.force:
            sys.exit("%s exists (--force replaces it)" % a.out)
        shutil.rmtree(a.out)
    rng = random.Random(a.seed)
    os.makedirs(os.path.join(a.out, "side", "results"))
    os.makedirs(os.path.join(a.out, "visual", "results"))
    shutil.copytree(a.jds, os.path.join(a.out, "side", "jds"))
    pdfs = [(a.labels[0], a.current), (a.labels[1], a.candidate)]
    side, vis = ["A", "B"], ["J", "K"]
    rng.shuffle(side); rng.shuffle(vis)
    skey, vkey = {}, {}
    for (name, pdf), s, v in zip(pdfs, side, vis):
        open(os.path.join(a.out, "side", "resume-%s.txt" % s), "w", encoding="utf-8").write(rev.resume_text(pdf))
        shutil.copy(pdf, os.path.join(a.out, "visual", "resume-%s.pdf" % v))
        skey[s] = [name, os.path.relpath(pdf, a.out)]
        vkey[v] = name
    json.dump(skey, open(os.path.join(a.out, "side-key.json"), "w"), indent=1)
    json.dump(vkey, open(os.path.join(a.out, "visual-key.json"), "w"), indent=1)
    print("%s: %d jds | side %s | visual %s" % (a.out, len(os.listdir(os.path.join(a.out, "side", "jds"))),
                                             {k: v[0] for k, v in skey.items()}, vkey))


if __name__ == "__main__":
    main()
