"""Triage scored files are read as data, never run (Centoist #4): toolkit/scored_io.py, cli/scored_check.py and the
tools that read scored files (merge_scored, li_scored, write_jobs, write_board_jobs) and the triage brief.

Every hostile payload tries to create a marker file when executed; the tests check it is refused and the marker never
appears. Fictional companies and ids only; temp dirs; no network, no browser."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import scored_io  # noqa: E402

PY = sys.executable
CLI = os.path.join(TK, "cli")


def hostile(marker):
    """Scored-file bodies that would create MARKER (or run other code) if they were executed."""
    m = repr(marker)
    return {
        "import": "import os\nB = [dict(i=0, score=7)]\nopen(%s, 'w').write('x')\n" % m,
        "call_in_value": "B = [dict(i=0, score=7, why=open(%s, 'w').write('x'))]\n" % m,
        "dunder_import": "B = [dict(i=0, score=7, why=__import__('os').system('echo > ' + %s))]\n" % m,
        "expr_stmt": "B = [dict(i=0, score=7)]\nopen(%s, 'w')\n" % m,
        "comprehension": "B = [dict(i=k, score=7) for k in [open(%s, 'w')]]\n" % m,
        "lambda": "B = [dict(i=0, score=(lambda: open(%s, 'w'))())]\n" % m,
        "fstring": "B = [dict(i=0, score=7, why=f\"{open(%s, 'w')}\")]\n" % m,
        "kwargs_unpack": "B = [dict(**{'i': 0, 'score': 7})]\n",
        "dict_unpack": "B = [{**{'i': 0}, 'score': 7}]\n",
        "binop": "B = [dict(i=0, score=7, why='a' + 'b')]\n",
        "attribute_call": "B = [dict(i=0, score=7).copy()]\n",
        "other_call": "B = [type('X', (), {})]\n",
        "positional_dict": "B = [dict([('i', 0), ('score', 7)])]\n",
        "annotated": "B: list = [dict(i=0, score=7)]\n",
        "chained": "B = C = [dict(i=0, score=7)]\n",
        "tuple_target": "B, C = [dict(i=0, score=7)], []\n",
        "name_value": "X = 7\nB = [dict(i=0, score=X)]\n",
        "walrus": "B = [dict(i=0, score=(x := 7))]\n",
        "function_def": "def f():\n    open(%s, 'w')\nB = [dict(i=0, score=7)]\n" % m,
        "class_def": "class K:\n    open(%s, 'w')\nB = [dict(i=0, score=7)]\n" % m,
        "decorator": "@open(%s, 'w')\ndef f(): pass\nB = []\n" % m,
        "if_block": "if True:\n    open(%s, 'w')\nB = []\n" % m,
        "with_block": "with open(%s, 'w'):\n    pass\nB = []\n" % m,
        "assign_call": "B = open(%s, 'w')\n" % m,
        "subscript": "B = [dict(i=0, score=[7][0])]\n",
        "inf": "B = [dict(i=0, score=1e999)]\n",
        "neg_inf": "B = [dict(i=0, score=7, extra=-1e999)]\n",
        "pos_inf": "B = [dict(i=0, score=7, extra=+1e999)]\n",
        "neg_inf_nested": "B = [dict(i=0, score=7, extra=[1, {'k': -1e999}])]\n",
        "repeated_kw": "B = [dict(i=0, score=7, score=10)]\n",
        "bytes": "B = [dict(i=0, score=7, why=b'x')]\n",
        "ellipsis": "B = [dict(i=0, score=...)]\n",
        "complex": "B = [dict(i=0, score=7j)]\n",
        "twice": "B = [dict(i=0, score=7)]\nB = [dict(i=1, score=9)]\n",
        "syntax": "B = [dict(i=0, score=7)\n",
        "null_byte": "B = [dict(i=0, score=7, why='a')]\x00\n",
        "deep": "B = [dict(i=0, score=7, why=" + "[" * 200 + "]" * 200 + ")]\n",
    }


class Loader(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.marker = os.path.join(self.d, "PWNED")

    def put(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return p

    def test_ordinary_files_load(self):
        p = self.put("s.py", '"""triage A"""\n# a comment\nB = [\n    dict(i=0, score=7, resume="backend", why="w", gaps="g"),\n'
                             '    {"i": 1, "score": 4.5, "resume": "ml", "why": "x: y", "gaps": "", "location": ["Remote (US)"]},\n'
                             '    dict(i=2, score=-0, ats=None, flag=True, delta=-1.5, big=-1e300),\n]\n')
        rows = scored_io.load(p, "B")
        self.assertEqual([r["i"] for r in rows], [0, 1, 2])
        self.assertEqual(rows[1]["score"], 4.5)
        self.assertEqual(rows[1]["location"], ["Remote (US)"])
        self.assertEqual((rows[2]["delta"], rows[2]["big"]), (-1.5, -1e300))   # finite negatives still load
        j = self.put("j.py", "J = [dict(id='4100000001', company='Acme', title='Software Engineer', ats='greenhouse', "
                             "score=7, resume='backend', why='w', gaps='g')]\n")
        self.assertEqual(scored_io.load(j, "J")[0]["company"], "Acme")
        js = self.put("s.json", json.dumps([{"i": 0, "score": 6, "resume": "ml"}]))
        self.assertEqual(scored_io.load(js, "B"), [{"i": 0, "score": 6, "resume": "ml"}])

    def test_hostile_files_refused_without_running(self):
        for name, body in hostile(self.marker).items():
            with self.subTest(name):
                p = self.put("h_%s.py" % name, body)
                with self.assertRaises(scored_io.ScoredFileError):
                    scored_io.load(p, "B")
                self.assertFalse(os.path.exists(self.marker), name)

    def test_schema_refusals(self):
        bad = {
            "score_high": "B = [dict(i=0, score=11)]", "score_negative": "B = [dict(i=0, score=-1)]",
            "score_bool": "B = [dict(i=0, score=True)]", "score_text": "B = [dict(i=0, score='9')]",
            "i_text": "B = [dict(i='0', score=7)]", "i_negative": "B = [dict(i=-1, score=7)]",
            "i_bool": "B = [dict(i=True, score=7)]", "i_missing": "B = [dict(score=7)]",
            "row_not_dict": "B = [[0, 7]]", "row_scalar": "B = [7]",
            "bad_key": "B = [{'i': 0, 'score': 7, 'status: x': 1}]", "key_newline": "B = [{'i': 0, 'a\\nb': 1}]",
            "key_trailing_newline": "B = [{'i': 0, 'score': 7, 'hold\\n': 1}]",
            "text_field_list": "B = [dict(i=0, score=7, why=['a'])]", "resume_int": "B = [dict(i=0, score=7, resume=3)]",
            "location_dict": "B = [dict(i=0, score=7, location={'a': 1})]",
        }
        for name, body in bad.items():
            with self.subTest(name):
                with self.assertRaises(scored_io.ScoredFileError):
                    scored_io.load(self.put("b_%s.py" % name, body + "\n"), "B")
        jbad = {
            "traversal": "J = [dict(id='../../etc/passwd', score=7)]",
            "newline": "J = [dict(id='4100000001\\nstatus: ready_to_fill', score=7)]",
            "trailing_newline": "J = [dict(id='4100000001\\n', score=7)]",
            "slash": "J = [dict(id='a/b', score=7)]", "empty": "J = [dict(id='', score=7)]",
            "none": "J = [dict(id=None, score=7)]", "float": "J = [dict(id=1.5, score=7)]",
            "company_int": "J = [dict(id='4100000001', company=5, score=7)]",
        }
        for name, body in jbad.items():
            with self.subTest(name):
                with self.assertRaises(scored_io.ScoredFileError):
                    scored_io.load(self.put("j_%s.py" % name, body + "\n"), "J")

    def test_missing_var_and_json_shapes(self):
        with self.assertRaises(scored_io.ScoredFileError):
            scored_io.load(self.put("j.py", "J = [dict(id='1', score=7)]\n"), "B")
        for name, text in {"dict": '{"i": 0}', "nan": '[{"i": 0, "score": NaN}]', "inf": '[{"i": 0, "score": Infinity}]',
                           "scalar_row": "[1]", "bad": "[{", "string": '"B = []"'}.items():
            with self.subTest(name):
                with self.assertRaises(scored_io.ScoredFileError):
                    scored_io.load(self.put("x_%s.json" % name, text), "B")

    def test_size_cap(self):
        p = self.put("big.py", "B = [dict(i=0, score=7, why=%r)]\n" % ("x" * 2000))
        old = scored_io.MAX_BYTES
        scored_io.MAX_BYTES = 1000
        try:
            with self.assertRaises(scored_io.ScoredFileError):
                scored_io.load(p, "B")
        finally:
            scored_io.MAX_BYTES = old

    def test_dump_is_byte_identical_to_old_repr_and_round_trips(self):
        rows = [{"i": 0, "score": 7, "resume": "backend", "why": "it's \"quoted\"\nand multi-line", "gaps": ""},
                {"i": 4100000002, "score": 6.5, "location": ["Remote (US)", "Springfield, IL"], "flag": None}]
        p = os.path.join(self.d, "out.py")
        scored_io.dump(rows, "B", p)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "B = %r\n" % rows)
        self.assertEqual(scored_io.load(p, "B"), rows)
        pj = os.path.join(self.d, "out.json")
        scored_io.dump(rows, "B", pj)
        self.assertEqual(scored_io.load(pj, "B"), rows)
        for bad in ([{"i": 0, "x": float("nan")}], [{"i": 0, "x": {1, 2}}], [{"i": 0, "x": object()}], ["row"]):
            with self.assertRaises(scored_io.ScoredFileError):
                scored_io.dump(bad, "B", p)
        with self.assertRaises(scored_io.ScoredFileError):
            scored_io.dump([], "import os;B", p)


class Tools(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.marker = os.path.join(self.d, "PWNED")
        self.evil = os.path.join(self.d, "evil.py")
        with open(self.evil, "w", encoding="utf-8") as f:
            f.write("import os\nB = [dict(i=0, score=7, resume='backend', why='w', gaps='g')]\n"
                    "J = [dict(id='4100000001', company='Acme', title='SWE', ats='greenhouse', score=7, resume='backend',"
                    " why='w', gaps='g')]\nopen(%r, 'w').write('x')\n" % self.marker)

    def run_py(self, *args):
        return subprocess.run([PY, "-I", "-X", "utf8", *args], capture_output=True, text=True, encoding="utf-8")

    def test_scored_check(self):
        ok = os.path.join(self.d, "ok.py")
        with open(ok, "w", encoding="utf-8") as f:
            f.write("B = [dict(i=0, score=7), dict(i=1, score=3)]\n")
        r = self.run_py(os.path.join(CLI, "scored_check.py"), ok)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "OK B: 2 rows"))
        r = self.run_py(os.path.join(CLI, "scored_check.py"), self.evil, "--var", "B")
        self.assertEqual(r.returncode, 2)
        self.assertIn("ERROR", r.stderr)
        r = self.run_py(os.path.join(CLI, "scored_check.py"), self.evil)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(self.marker))

    def test_merge_scored_refuses_and_writes_nothing(self):
        out = os.path.join(self.d, "merged.py")
        r = self.run_py(os.path.join(CLI, "merge_scored.py"), out, self.evil, "--var", "B")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(out))
        self.assertFalse(os.path.exists(self.marker))

    def test_merge_scored_output_unchanged(self):
        parts = []
        for n, body in enumerate(("B = [dict(i=0, score=7, why='a: b'), dict(i=1, score=4)]\n",
                                  "B = [{'i': 1, 'score': 9}, {'i': 2, 'score': 6.5, 'gaps': 'it\\'s \"x\"'}]\n")):
            parts.append(os.path.join(self.d, "p%d.py" % n))
            with open(parts[-1], "w", encoding="utf-8") as f:
                f.write(body)
        out = os.path.join(self.d, "merged.py")
        r = self.run_py(os.path.join(CLI, "merge_scored.py"), out, *parts, "--var", "B", "--drop", "0")
        self.assertEqual(r.returncode, 0, r.stderr)
        want = [{"i": 1, "score": 4}, {"i": 2, "score": 6.5, "gaps": "it's \"x\""}]
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read(), "B = %r\n" % want)   # the old exec-era output, byte for byte

    def test_li_scored_refuses(self):
        os.makedirs(os.path.join(self.d, "LI", "A"))
        shutil.copy(self.evil, os.path.join(self.d, "LI", "A", "scored.py"))
        with open(os.path.join(self.d, "jds.json"), "w", encoding="utf-8") as f:
            json.dump({"0": {"title": "SWE | Acme | LinkedIn"}}, f)
        out = os.path.join(self.d, "scored_li.py")
        r = self.run_py(os.path.join(CLI, "li_scored.py"), self.d, out)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(out))
        self.assertFalse(os.path.exists(self.marker))

    def test_write_jobs_refuses(self):
        work = os.path.join(self.d, "work")
        os.makedirs(work)
        for n in ("jds.json", "cards.json"):
            with open(os.path.join(work, n), "w", encoding="utf-8") as f:
                json.dump({"4100000001": {"jd": "x", "lines": []}}, f)
        out = os.path.join(self.d, "jobs")
        os.makedirs(out)
        r = self.run_py(os.path.join(CLI, "write_jobs.py"), work, self.evil, "--run", "t", "--out", out)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(os.listdir(out), [])
        self.assertFalse(os.path.exists(self.marker))

    def test_write_board_jobs_refuses(self):
        tmp = os.path.join(self.d, "pipe")
        os.makedirs(os.path.join(tmp, "toolkit", "cli"))
        for rel in ("cli/write_board_jobs.py", "cli/boards_common.py", "jobfiles.py", "scored_io.py"):
            shutil.copy(os.path.join(TK, rel), os.path.join(tmp, "toolkit", rel))
        rows = os.path.join(self.d, "rows.json")
        with open(rows, "w", encoding="utf-8") as f:
            json.dump([dict(source="freehire", company="Acme", title="SWE", locations=["Remote (US)"],
                            apply_url="https://jobs.lever.co/acme/1", posted="2099-12-10T12:00:00Z", ats="lever",
                            ats_published=None, salary=None, jd="JD")], f)
        r = self.run_py(os.path.join(tmp, "toolkit", "cli", "write_board_jobs.py"), rows, self.evil, "--run", "t")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(tmp, "jobs")) and os.listdir(os.path.join(tmp, "jobs")))
        self.assertFalse(os.path.exists(self.marker))

    def test_no_exec_left_in_readers_or_brief(self):
        for rel in ("cli/merge_scored.py", "cli/li_scored.py", "cli/write_jobs.py", "cli/write_board_jobs.py",
                    "cli/brief.py", "cli/scored_check.py", "scored_io.py"):
            with open(os.path.join(TK, rel), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            self.assertFalse(calls & {"exec", "eval", "compile", "__import__"}, rel)
        with open(os.path.join(os.path.dirname(TK), "prompts", "triage.md"), encoding="utf-8") as f:
            self.assertNotIn("exec(", f.read())
        sys.path.insert(0, CLI)
        import brief
        text = brief._build_triage("triage-board", os.path.join(self.d, "W"))
        self.assertIn("toolkit/cli/scored_check.py", text)
        self.assertNotIn("exec(", text)


if __name__ == "__main__":
    unittest.main()
