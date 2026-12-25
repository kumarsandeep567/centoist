"""The board / LinkedIn title filter and two lexicon rows.

exclude_titles (settings.json, a list of regexes, default []) is joined case-insensitively with a fixed base
(security / SOC / pentest / GRC / cyber / IT support / helpdesk / recruiting / sales / account exec) when
cli/boards_common.py is imported; title_ok() and LinkedIn's li_prefilter both read the result. Off by default, so
embedded, firmware and intern titles pass; applied when set (checked in a fresh interpreter, since the value is read
at import); the base always applies.

Lexicon (cli/resume_eval.py): a bare "provenance" matches no row, "data lineage" counts under the ETL / data
pipelines row, and the knowledge-graphs row still matches a graph database.

Standard library only; no browser, no network. The profile is the temporary test profile, and the cards and outputs go
to temporary folders, never the real jobs/. Every title and company is made up."""
import builtins
import json
import os
import subprocess
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TK, "cli")
for p in (CLI, TK):
    if p not in sys.path:
        sys.path.insert(0, p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

from profile_fixture import settings_with  # noqa: E402  (must load first)
import boards_common  # noqa: E402
import resume_eval as rev  # noqa: E402

# Titles the generic engineering INCLUDE accepts, so only EXCLUDE decides them.
OPT_IN = ["Embedded Software Engineer", "Software Engineer Intern", "Firmware Software Engineer"]
BASE = ["Security Software Engineer", "SOC Platform Engineer", "Backend Engineer, Pentest Tooling",
        "GRC Platform Developer", "Cybersecurity Software Engineer", "IT Support Developer",
        "Helpdesk Platform Engineer", "Recruiting Platform Engineer", "Software Engineer, Sales Tools",
        "Account Executive, Developer Platform"]
PLAIN = ["Software Engineer", "Backend Engineer", "Software Engineer, Security Clearance Required"]
SETTING = ["embedded", r"\bintern\b", "FIRMWARE"]        # upper case on purpose: the match ignores case


def child(code):
    """Run `code` in a fresh interpreter that sees the test profile (CENTOIST_PROFILE): EXCLUDE is built at import."""
    pre = "import sys, json; sys.path[:0] = [%r, %r]\nimport builtins\n" % (CLI, TK) + \
          "for n in ('js', 'page_info', 'cdp', 'attach', 'wait'): setattr(builtins, n, lambda *a, **k: None)\n"
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", pre + code], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


TITLE_OK = ("import boards_common as b\n"
            "print(json.dumps({t: [b.title_ok(t), bool(b.EXCLUDE.search(t))] for t in %r}))" % (OPT_IN + BASE + PLAIN))


class ExcludeTitlesInProcess(unittest.TestCase):
    """The module loaded with the default test settings (no exclude_titles)."""

    def test_opt_in_titles_pass_by_default(self):
        for t in OPT_IN:
            self.assertTrue(boards_common.title_ok(t), t)
            self.assertIsNone(boards_common.EXCLUDE.search(t), t)

    def test_base_exclusions_always_on(self):
        for t in BASE:
            self.assertFalse(boards_common.title_ok(t), t)
            self.assertIsNotNone(boards_common.EXCLUDE.search(t), t)

    def test_clearance_is_not_security(self):
        self.assertTrue(boards_common.title_ok("Software Engineer, Security Clearance Required"))
        self.assertTrue(boards_common.title_ok("Software Engineer (security-clearance eligible)"))
        self.assertFalse(boards_common.title_ok("Software Engineer, Security Operations"))

    def test_plain_titles_pass(self):
        for t in PLAIN:
            self.assertTrue(boards_common.title_ok(t), t)


class ExcludeTitlesFreshProcess(unittest.TestCase):
    """exclude_titles is read when boards_common is imported, so each setting gets its own interpreter."""

    def test_off_by_default(self):
        with settings_with():
            got = child(TITLE_OK)
        for t in OPT_IN + PLAIN:
            self.assertEqual(got[t], [True, False], t)
        for t in BASE:
            self.assertEqual(got[t], [False, True], t)

    def test_empty_list_is_the_default(self):
        with settings_with(exclude_titles=[]):
            got = child(TITLE_OK)
        for t in OPT_IN:
            self.assertEqual(got[t], [True, False], t)

    def test_applied_when_set_and_base_kept(self):
        with settings_with(exclude_titles=SETTING):
            got = child(TITLE_OK)
        for t in OPT_IN + BASE:
            self.assertEqual(got[t], [False, True], t)
        for t in PLAIN:                                   # the setting adds patterns; it does not widen the base
            self.assertEqual(got[t], [True, False], t)

    def test_only_the_named_patterns_are_added(self):
        with settings_with(exclude_titles=[r"\bintern\b"]):
            got = child(TITLE_OK)
        self.assertEqual(got["Software Engineer Intern"], [False, True])
        self.assertEqual(got["Embedded Software Engineer"], [True, False])
        self.assertEqual(got["Firmware Software Engineer"], [True, False])
        self.assertEqual(got["Security Software Engineer"], [False, True])


class LinkedInPrefilterFollowsTheSetting(unittest.TestCase):
    CARDS = {"4000000201": {"lines": ["Embedded Software Engineer", "Lakeside Labs", "1 hour ago"]},
             "4000000202": {"lines": ["Software Engineer Intern", "Lakeside Labs", "2 hours ago"]},
             "4000000203": {"lines": ["Security Software Engineer", "Lakeside Labs", "3 hours ago"]},
             "4000000204": {"lines": ["Software Engineer, Sales Tools", "Lakeside Labs", "4 hours ago"]},
             "4000000205": {"lines": ["Backend Engineer", "Lakeside Labs", "5 hours ago"]}}

    def run_li(self):
        with tempfile.TemporaryDirectory() as d:
            cards, out = os.path.join(d, "cards.json"), os.path.join(d, "keep.json")
            with open(cards, "w", encoding="utf-8") as f:
                json.dump(self.CARDS, f)
            p = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(CLI, "li_prefilter.py"),
                                cards, out], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ))
            self.assertEqual(p.returncode, 0, p.stderr)
            with open(out, encoding="utf-8") as f:
                return sorted(json.load(f))

    def test_default_drops_only_the_base(self):
        with settings_with():
            self.assertEqual(self.run_li(), ["4000000201", "4000000202", "4000000205"])

    def test_setting_drops_the_named_titles(self):
        with settings_with(exclude_titles=SETTING):
            self.assertEqual(self.run_li(), ["4000000205"])


class LexiconRows(unittest.TestCase):
    @staticmethod
    def hits(text):
        return {n for n, rx in rev.SKILLS if rx.search(text)}

    def test_knowledge_graph_row(self):
        self.assertIn("knowledge graphs", self.hits("Neo4j or another graph database"))

    def test_provenance_alone_not_counted(self):
        self.assertEqual(self.hits("provenance"), set())
        self.assertEqual(self.hits("Record the provenance of each artifact"), set())
        self.assertFalse([n for n, _ in rev.SKILLS if "provenance" in n.lower() or n.lower() == "data lineage"])

    def test_data_lineage_counts_under_pipelines(self):
        rx = rev.rx_of("ETL/data pipelines")
        for text in ("data lineage", "Data Lineage", "Own data lineage across the warehouse"):
            self.assertTrue(rx.search(text), text)
        self.assertEqual(self.hits("data lineage"), {"ETL/data pipelines"})
        jd = "Requirements:\n- 2 years of experience with data lineage tooling\n"
        found, _ = rev.jd_terms(jd)
        self.assertEqual(found.get("ETL/data pipelines"), "req")
        self.assertFalse(rx.search("lineage"))                 # the bare word is not the row


if __name__ == "__main__":
    unittest.main()
