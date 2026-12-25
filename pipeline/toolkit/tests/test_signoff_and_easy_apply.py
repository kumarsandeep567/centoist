"""The same-company sign-off and the 60-day sponsorship consistency check, the Easy Apply rules, the
apply-order sorter and moving stale found files into jobs/closed/."""
import builtins
import datetime
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import apply_order  # noqa: E402
import close_stale  # noqa: E402
import company_signoff  # noqa: E402
import gate as g  # noqa: E402
import jobfiles  # noqa: E402
import same_company as sc  # noqa: E402


def jobtext(company="Acme", title="SWE", status="ready_to_fill", extra="", notes="n", answers="", jd="jd", score=8):
    return ("---\ncompany: %s\ntitle: %s\nscore: %s\nstatus: %s\nlocation: Springfield, IL\n%s---\n\n## Why it matched\nx\n\n"
            "## Gaps\nnone\n\n## Notes\n%s\n%s\n## Job description\n%s\n" % (company, title, score, status, extra, notes, answers, jd))


class Folder(unittest.TestCase):
    """A temp folder of job files that jobfiles.paths() / find() return instead of jobs/."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.files = []
        sc._FM.clear()
        self.p1 = mock.patch.object(jobfiles, "paths", lambda active=True, closed=True: sorted(self.files))
        self.p2 = mock.patch.object(jobfiles, "find", lambda n: os.path.join(self.d, os.path.basename(n)))
        self.p1.start()
        self.p2.start()

    def tearDown(self):
        self.p1.stop()
        self.p2.stop()
        sc._FM.clear()
        shutil.rmtree(self.d)

    def add(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        self.files.append(p)
        return p


class Earlier(Folder):
    def test_counts_applied_statuses_and_dates(self):
        self.add("a.md", jobtext(status="submitted", extra="applied: 2099-12-01\n"))
        self.add("b.md", jobtext(status="rejected", title="MLE", extra="applied: 2099-11-01\n"))
        self.add("c.md", jobtext(status="interviewing", title="Platform Engineer"))
        self.add("d.md", jobtext(status="skipped", title="Data", extra="applied: 2099-10-20\n"))   # applied date counts
        self.add("e.md", jobtext(status="found", title="Other"))
        self.add("f.md", jobtext(status="ready_to_fill", title="Queued"))
        me = self.add("me.md", jobtext())
        rows = sc.earlier("Acme", exclude=me)
        self.assertEqual([r["file"] for r in rows], ["c.md", "d.md", "b.md", "a.md"])   # sorted by applied date
        self.assertEqual(rows[-1]["applied"], "2099-12-01")

    def test_company_key_and_exclude(self):
        self.add("a.md", jobtext(company="Acme, Inc.", status="submitted"))
        self.add("x.md", jobtext(company="Acme Bank", status="submitted"))
        me = self.add("me.md", jobtext(status="submitted"))
        self.assertEqual([r["file"] for r in sc.earlier("Acme", exclude=me)], ["a.md"])
        self.assertEqual(sc.earlier("", exclude=me), [])

    def test_cache_follows_edits(self):
        p = self.add("a.md", jobtext(status="ready_to_fill"))
        self.assertEqual(sc.earlier("Acme"), [])
        with open(p, "w", encoding="utf-8") as f:
            f.write(jobtext(status="submitted"))
        os.utime(p, (1, 1))
        self.assertEqual(len(sc.earlier("Acme")), 1)


class SignedOff(unittest.TestCase):
    def test_field(self):
        self.assertTrue(sc.signed_off(jobtext(extra='signoff: "user, 2099-12-12: apply"\n')))
        self.assertFalse(sc.signed_off(jobtext(extra="signoff:\n")))

    def test_legacy_notes(self):
        for n in ("Same-company sign-off: Example Corp SWE II submitted; user OK to apply here too",
                  "same-company sign-off given (earlier: Platform Engineer)", "signed off by the user 2099-11-29",
                  "user signed off in chat ('yes')", "re-application queued by the user on Telegram",
                  "User, 2099-11-29: apply; user consent given to apply here too"):
            self.assertTrue(sc.signed_off(jobtext(notes=n)), n)

    def test_not_signed_off(self):
        for n in ("Earlier application(s) at Acme: SWE (submitted 2099-12-01); waiting on user sign-off",
                  "waiting for the user's sign-off", "same-company sign-off needed", "stakeholder sign-off on releases"):
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)
        # sign-off wording in the JD (a duty) is not the user's sign-off
        self.assertFalse(sc.signed_off(jobtext(jd="same-company sign-off given by finance; user signed off")))


class Check(Folder):
    def test_fail_until_signed_off(self):
        self.add("a.md", jobtext(status="submitted", extra="applied: 2099-12-01\n"))
        me = self.add("me.md", jobtext())
        msg = sc.check(me, jobtext(), "Acme")
        self.assertIn("SAME COMPANY: earlier application(s) at Acme: SWE (submitted 2099-12-01)", msg)
        self.assertIn("company_signoff.py", msg)
        self.assertEqual(sc.check(me, jobtext(extra='signoff: "user: yes"\n'), "Acme"), "")
        self.assertEqual(sc.check(me, jobtext(), "Other Co"), "")


class Sponsorship(Folder):
    def test_needs_sponsorship(self):
        Q = "Will you now or in the future require sponsorship for employment visa status?"
        W = "Are you authorized to work in the US without requiring employer sponsorship?"
        self.assertTrue(sc.needs_sponsorship(Q, "Yes"))
        self.assertFalse(sc.needs_sponsorship(Q, "No"))
        self.assertFalse(sc.needs_sponsorship(W, "Yes"))
        self.assertTrue(sc.needs_sponsorship(W, "No"))
        self.assertTrue(sc.needs_sponsorship("Do you need visa sponsorship?", "I will need H-1B sponsorship later"))
        self.assertIsNone(sc.needs_sponsorship("Do you need visa sponsorship?", "Maybe"))
        self.assertIsNone(sc.needs_sponsorship("Do you need visa sponsorship?", ""))
        # an authorization question that only mentions sponsorship in a note says nothing about needing it
        self.assertIsNone(sc.needs_sponsorship("Are you legally authorized to work in the US? We cannot sponsor visas.", "Yes"))
        self.assertIsNone(sc.needs_sponsorship("Are you on a visa?", "Yes"))

    def test_answers_block(self):
        t = jobtext(answers="### Answers sent (gate 2099-12-01)\n- Will you require sponsorship? -> Yes\n- Name -> X\n"
                            "- Authorized without sponsorship? -> No\n")
        self.assertEqual(sc.sponsorship_answers(t), [("Will you require sponsorship?", "Yes"),
                                                     ("Authorized without sponsorship?", "No")])
        self.assertEqual(sc.sponsorship_answers(jobtext()), [])

    def test_mismatch_within_60_days(self):
        ans = "### Answers sent\n- Will you require sponsorship? -> Yes\n"
        self.add("a.md", jobtext(status="submitted", extra="applied: 2099-11-20\n", answers=ans))
        me = self.add("me.md", jobtext())
        today = datetime.date(2099, 12, 12)
        w = sc.sponsorship_mismatch("Acme", False, exclude=me, today=today)
        self.assertIn("SPONSORSHIP: this form says sponsorship is not needed", w)
        self.assertIn("said it is needed", w)
        self.assertEqual(sc.sponsorship_mismatch("Acme", True, exclude=me, today=today), "")
        self.assertEqual(sc.sponsorship_mismatch("Acme", None, exclude=me, today=today), "")
        self.assertEqual(sc.sponsorship_mismatch("Acme", False, exclude=me, today=datetime.date(2100, 1, 20)), "")


class SignoffCli(Folder):
    def test_signoff_writes_field_and_note(self):
        p = self.add("me.md", jobtext())
        company_signoff.signoff(p, "user, 2099-12-12: 'yes'", today="2099-12-12")
        t = open(p, encoding="utf-8").read()
        self.assertIn('signoff: "user, 2099-12-12: \'yes\'"', t.split("\n---\n")[0])
        self.assertIn("2099-12-12: same-company sign-off by the user: user, 2099-12-12: 'yes'", t)
        self.assertTrue(sc.signed_off(t))

    def test_listing_exit_code(self):
        self.add("a.md", jobtext(status="submitted", extra="applied: 2099-12-01\n"))
        p = self.add("me.md", jobtext())
        with mock.patch("sys.stdout"):
            self.assertEqual(company_signoff.main([p]), 1)
            company_signoff.signoff(p, "user: yes")
            sc._FM.clear()
            self.assertEqual(company_signoff.main([p]), 0)


class EasyApply(unittest.TestCase):
    LI = "https://www.linkedin.com/jobs/view/1/apply"

    def ea(self, url=None, notes="Employer site: none found (board, freehire, careers page)", **fm):
        f = {"score": 8, "applicants": 20}
        f.update(fm)
        extra = "".join("%s: %s\n" % kv for kv in fm.items() if kv[0] in ("released", "posted_raw"))
        return g.easy_apply_check(f, jobtext(extra=extra, notes=notes), url or self.LI)

    def test_only_on_linkedin(self):
        self.assertEqual(self.ea(url="https://boards.greenhouse.io/x/jobs/1", score=6, applicants=500, notes="n"), ([], []))

    def test_over_100_needs_7(self):
        f, _ = self.ea(score=6, applicants=101)
        self.assertTrue(f and f[0].startswith("EASY APPLY: 101 applicants needs a score of 7+"))
        self.assertEqual(self.ea(score=7, applicants=101)[0], [])
        self.assertEqual(self.ea(score=6, applicants=100)[0], [])
        self.assertTrue(self.ea(score=6, applicants=20, applicants_premium=250)[0])

    def test_repost(self):
        self.assertTrue(self.ea(posted_raw='"LinkedIn Reposted 3 days ago"')[0])
        self.assertTrue(self.ea(notes="Employer site: none found. LinkedIn job page says Reposted 2 weeks ago.")[0])
        self.assertEqual(self.ea(posted_raw='"LinkedIn Posted 3 hours ago"')[0], [])

    def test_release_lifts_fails(self):
        self.assertEqual(self.ea(score=6, applicants=101, posted_raw='"Reposted 1 day ago"', released='"user: go"')[0], [])

    def test_employer_search_warning(self):
        self.assertEqual(self.ea()[1], [])
        for n in ("no employer posting on Greenhouse / careers page", "Employer's careers page: not found",
                  "not on its own site or freehire"):
            self.assertEqual(self.ea(notes=n)[1], [], n)
        w = self.ea(notes="Easy Apply filled.")[1]
        self.assertTrue(w and w[0].startswith("EASY APPLY: Notes record no search"))


class GateCallSites(unittest.TestCase):
    def _gate(self, text, url, earlier=(), mismatch=""):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            form = ('{"qa": [{"q": "Will you require sponsorship?", "a": "No", "k": "radio"}], "files": '
                    '["Resume-Backend.pdf"], "body": "", "bn": []}')
            fake_log = type(sys)("answers_log")
            fake_log.record = lambda *a, **k: None
            seen = {}

            def fake_mismatch(company, current, exclude=None, today=None):
                seen["current"] = current
                return mismatch
            with mock.patch.object(builtins, "js", lambda *a, **k: form), \
                 mock.patch.object(builtins, "page_info", lambda *a, **k: {"url": url}), \
                 mock.patch.object(g, "_ashby_tiers", lambda *a, **k: []), \
                 mock.patch.object(g, "posting_locations", lambda *a, **k: ([], None)), \
                 mock.patch.object(g, "logged_form_upload", lambda *a, **k: None), \
                 mock.patch.object(sc, "earlier", lambda company, exclude=None: list(earlier)), \
                 mock.patch.object(sc, "sponsorship_mismatch", fake_mismatch), \
                 mock.patch.dict(sys.modules, {"answers_log": fake_log}):
                fails, warns = g.gate(p, verbose=False)
            return fails, warns, seen
        finally:
            shutil.rmtree(d)

    def test_same_company_fail_and_mismatch_warn(self):
        prior = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": "2099-12-01"}]
        f, w, seen = self._gate(jobtext(), "https://boards.greenhouse.io/acme/jobs/1", earlier=prior, mismatch="SPONSORSHIP: x")
        self.assertTrue([x for x in f if x.startswith("SAME COMPANY")], f)
        self.assertIn("SPONSORSHIP: x", w)
        self.assertIs(seen["current"], False)     # the form's "No" to the sponsorship question
        f, _, _ = self._gate(jobtext(extra='signoff: "user: ok"\n'), "https://boards.greenhouse.io/acme/jobs/1", earlier=prior)
        self.assertFalse([x for x in f if x.startswith("SAME COMPANY")], f)

    def test_easy_apply_call_site(self):
        f, w, _ = self._gate(jobtext(score=6, extra="applicants: 101\n"), "https://www.linkedin.com/jobs/view/1/apply")
        self.assertTrue([x for x in f if x.startswith("EASY APPLY: 101 applicants")], f)
        self.assertTrue([x for x in w if x.startswith("EASY APPLY: Notes record no search")], w)


class ApplyOrder(unittest.TestCase):
    NOW = datetime.datetime(2099, 12, 12, 18, 0, tzinfo=datetime.timezone.utc)

    def test_tiers(self):
        t = lambda **fm: apply_order.tier(fm, self.NOW)
        self.assertEqual(t(priority="top (user, 2099-12-12)", posted="2099-10-01T00:00:00Z"), 0)
        self.assertEqual(t(posted="2099-12-12T06:00:00Z"), 1)
        self.assertEqual(t(posted="2099-12-12T00:00:00Z"), 2)            # date only: not "last 24 h"
        self.assertEqual(t(posted="2099-12-12"), 2)
        self.assertEqual(t(posted="2099-12-06T10:00:00Z"), 2)
        self.assertEqual(t(posted="2099-11-01T10:00:00Z"), 3)
        self.assertEqual(t(posted=""), 3)
        self.assertEqual(t(posted="soon"), 3)
        self.assertEqual(t(), 3)

    def test_order(self):
        items = [("old", {"posted": "2099-11-01T10:00:00Z", "applicants": 1}),
                 ("week-crowded", {"posted": "2099-12-10T10:00:00Z", "applicants": 5, "applicants_premium": 250}),
                 ("week-many", {"posted": "2099-12-10T10:00:00Z", "applicants": 80}),
                 ("week-none", {"posted": "2099-12-10T10:00:00Z"}),
                 ("week-few", {"posted": "2099-12-09T10:00:00Z", "applicants": 10}),
                 ("day-older", {"posted": "2099-12-12T02:00:00Z", "applicants": 5}),
                 ("day-newer", {"posted": "2099-12-12T09:00:00Z", "applicants": 5}),
                 ("prio-old", {"priority": "top", "posted": "2099-11-01T10:00:00Z"}),
                 ("prio-new", {"priority": "top", "posted": "2099-12-01T10:00:00Z", "applicants": 999})]
        got = [p for p, _ in apply_order.order(items, self.NOW)]
        self.assertEqual(got, ["prio-new", "prio-old", "day-newer", "day-older", "week-few", "week-none", "week-many",
                               "week-crowded", "old"])


class CloseStale(Folder):
    def test_stale(self):
        self.add("old-low.md", jobtext(status="found", score=4, extra="found: 2099-10-01T10:00:00\n"))
        self.add("old-six.md", jobtext(status="found", score=6, extra="found: 2099-10-01T10:00:00\n"))
        self.add("new-low.md", jobtext(status="found", score=4, extra="found: 2099-12-01T10:00:00\n"))
        self.add("skipped.md", jobtext(status="skipped"))
        self.add("ready.md", jobtext(status="ready_to_fill", score=4, extra="found: 2099-10-01T10:00:00\n"))
        got = sorted(os.path.basename(p) for p in close_stale.stale(today=datetime.date(2099, 12, 12)))
        self.assertEqual(got, ["old-low.md", "skipped.md"])

    def test_dry_run_moves_nothing(self):
        p = self.add("skipped.md", jobtext(status="skipped"))
        with mock.patch.object(jobfiles, "place") as pl, mock.patch("sys.stdout"):
            close_stale.main([])
            pl.assert_not_called()
            close_stale.main(["--write"])
            pl.assert_called_once_with(p)


class SignoffEdges(Folder):
    """Edge cases: false sign-offs, negated sponsorship answers, Easy Apply rule 1, text applicant
    counts, 'not reposted', and boundaries no test sat on."""

    def test_label_and_wait_wording_is_not_a_signoff(self):
        for n in ("Earlier Example Corp applications exist: same-company sign-off before tailoring.",
                  "Awaiting same-company sign-off.", "same-company sign-off asked in the batch message",
                  "user consent pending to apply here", "no user consent yet to apply",
                  "earlier Example Corp application 2099-10-22 (same-company sign-off). Waiting on the user.",
                  "Waiting on the user's same-company sign-off.", "Sign-off given? not yet; ask the user"):
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)

    def test_given_wording(self):
        for n in ("2099-12-12: same-company sign-off by the user: yes", "Sign-off given by the user on Telegram.",
                  "same-company sign-off received 2099-12-01"):
            self.assertTrue(sc.signed_off(jobtext(notes=n)), n)
        # an old-style sign-off line in the front matter counts too
        self.assertTrue(sc.signed_off(jobtext(extra='note: "signed off by the user 2099-11-29"\n')))

    def test_negated_sponsorship_answers(self):
        Q = "Will you require visa sponsorship?"
        for a in ("I don't require sponsorship", "I don\u2019t need sponsorship", "I will not require sponsorship",
                  "I do not need sponsorship", "No sponsorship required", "Authorized to work without sponsorship"):
            self.assertIs(sc.needs_sponsorship(Q, a), False, a)
        for a in ("I will require sponsorship", "I will need H-1B sponsorship later"):
            self.assertIs(sc.needs_sponsorship(Q, a), True, a)
        self.assertIs(sc.needs_sponsorship("Is visa sponsorship required?", "No"), False)   # sponsor-then-require

    def test_rejected_without_applied_date_and_blank_company(self):
        self.add("a.md", jobtext(status="rejected"))
        self.add("b.md", "---\ntitle: T\nstatus: submitted\n---\n\n## Notes\nn\n\n## Job description\njd\n")
        me = self.add("me.md", jobtext())
        self.assertEqual([r["file"] for r in sc.earlier("Acme", exclude=me)], ["a.md"])
        self.assertEqual(sc.earlier("", exclude=me), [])
        self.assertEqual(sc.earlier("   ", exclude=me), [])

    def test_answers_block_stops_at_next_section(self):
        t = jobtext(answers="### Answers sent\n- Will you require sponsorship? -> No\n\n## Later\n- Will you require sponsorship? -> Yes\n")
        self.assertEqual(sc.sponsorship_answers(t), [("Will you require sponsorship?", "No")])

    def test_window_boundary_and_unparsed_earlier_answer(self):
        self.add("a.md", jobtext(status="submitted", extra="applied: 2099-10-13\n",
                                 answers="### Answers sent\n- Will you require sponsorship? -> Yes\n"))
        self.add("b.md", jobtext(status="submitted", title="B", extra="applied: 2099-12-01\n",
                                 answers="### Answers sent\n- Will you require sponsorship? -> Maybe later\n"))
        me = self.add("me.md", jobtext())
        self.assertTrue(sc.sponsorship_mismatch("Acme", False, exclude=me, today=datetime.date(2099, 12, 12)))   # 60 days
        self.assertEqual(sc.sponsorship_mismatch("Acme", False, exclude=me, today=datetime.date(2099, 12, 13)), "")


class EasyApplyEdges(EasyApply):
    def test_employer_posting_in_the_file(self):
        f, _ = self.ea(apply_url="https://boards.greenhouse.io/acme/jobs/1", ats="greenhouse")
        self.assertTrue(f and "names the employer's own posting" in f[0], f)
        self.assertTrue(self.ea(ats="ashby")[0])
        self.assertTrue(self.ea(apply_url="https://jobs.lever.co/acme/1")[0])
        self.assertEqual(self.ea(apply_url="https://www.linkedin.com/jobs/view/1", ats="linkedin")[0], [])
        self.assertEqual(self.ea(apply_url="https://boards.greenhouse.io/acme/jobs/1", ats="greenhouse",
                                 released='"user: go"')[0], [])

    def test_text_premium_count(self):
        f, _ = self.ea(score=6, applicants=109, applicants_premium='"Applicants (Easy Apply) 109, read 2099-12-12"')
        self.assertTrue(f and "109 applicants" in f[0], f)
        self.assertTrue(self.ea(score=6, applicants=20, applicants_premium="1,250 clicked apply")[0])

    def test_not_reposted(self):
        for n in ("Employer site: none found. Not reposted (Posted 2 h ago).", "Employer site: none found. Never reposted."):
            self.assertEqual(self.ea(notes=n)[0], [], n)


class GateAndOrderEdges(GateCallSites):
    def test_first_sponsorship_answer_is_used(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            with open(p, "w", encoding="utf-8") as f:
                f.write(jobtext())
            form = ('{"qa": [{"q": "Name", "a": "X", "k": "text"}, {"q": "Will you require sponsorship?", "a": "No", "k": "radio"}],'
                    ' "files": ["Resume-Backend.pdf"], "body": "", "bn": []}')
            fake_log = type(sys)("answers_log")
            fake_log.record = lambda *a, **k: None
            seen = {}
            with mock.patch.object(builtins, "js", lambda *a, **k: form), \
                 mock.patch.object(builtins, "page_info", lambda *a, **k: {"url": "https://boards.greenhouse.io/a/jobs/1"}), \
                 mock.patch.object(g, "_ashby_tiers", lambda *a, **k: []), \
                 mock.patch.object(g, "posting_locations", lambda *a, **k: ([], None)), \
                 mock.patch.object(g, "logged_form_upload", lambda *a, **k: None), \
                 mock.patch.object(sc, "earlier", lambda company, exclude=None: []), \
                 mock.patch.object(sc, "sponsorship_mismatch", lambda c, cur, exclude=None, today=None: seen.setdefault("cur", cur) and ""), \
                 mock.patch.dict(sys.modules, {"answers_log": fake_log}):
                g.gate(p, verbose=False)
            self.assertIs(seen["cur"], False)
        finally:
            shutil.rmtree(d)

    def test_tier_bounds(self):
        now = ApplyOrder.NOW
        t = lambda **fm: apply_order.tier(fm, now)
        self.assertEqual(t(posted="2099-12-11T19:00:00Z"), 1)      # 23 h
        self.assertEqual(t(posted="2099-12-11T17:00:00Z"), 2)      # 25 h
        self.assertEqual(t(posted="2099-12-05T19:00:00Z"), 2)      # 6 days 23 h
        self.assertEqual(t(posted="2099-12-05T17:00:00Z"), 3)      # 7 days 1 h
        self.assertEqual(t(posted="2099-12-12T00:00:00+00:00"), 2)  # midnight with an offset is a date only
        self.assertEqual(t(posted="2099-12-12T10:00:00+00:00"), 1)


class SignoffMore(Folder):
    """Each negation word, phrasing and parse detail decides a case alone."""

    def test_neg_pre_words_and_gap(self):
        for w in ("no", "not", "awaiting", "await", "waiting", "wait", "pending", "before", "need", "needs", "without", "ask", "asked",
                  "asking", "until", "if", "once"):
            self.assertFalse(sc.signed_off(jobtext(notes="%s signed off by the user." % w)), w)
        self.assertFalse(sc.signed_off(jobtext(notes="Not yet signed off by the user.")))
        self.assertFalse(sc.signed_off(jobtext(notes="Not yet formally signed off by the user.")))
        self.assertFalse(sc.signed_off(jobtext(notes="Not yet very formally signed off by the user.")))     # 3-word gap
        for n in ("Not yet, as of today, signed off by the user.", "The user has not, as far as we know, signed off by the user",
                  "Hasn't, as of now, given it: sign-off given?"):
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)
        self.assertTrue(sc.signed_off(jobtext(notes="Not yet urgent. Signed off by the user.")))
        self.assertTrue(sc.signed_off(jobtext(notes="Signed off by the user.")))

    def test_neg_post_words(self):
        for w in ("needed", "required", "yet", "asked", "requested", "pending", "?"):
            self.assertFalse(sc.signed_off(jobtext(notes="Sign-off given %s" % w)), w)
        self.assertTrue(sc.signed_off(jobtext(notes="Sign-off given on Telegram.")))

    def test_same_company_phrasings(self):
        for n in ("same-company sign-off from the user (Telegram)", "same-company sign-off recorded 2099-12-01"):
            self.assertTrue(sc.signed_off(jobtext(notes=n)), n)
        self.assertFalse(sc.signed_off(jobtext(notes="Waiting on user sign-off; see the batch message.")))
        # a waiting line followed by "given" is still a wait
        for n in ("waiting for user sign-off given the earlier rejection", "waiting on user sign-off given 2 earlier applications",
                  "waiting on the user's sign-off given the cap", "wait for sign-off given", "Waiting on the user: sign-off given?"):
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)
        # a finished wait in an earlier clause does not cancel a later sign-off
        for n in ("Was waiting; user signed off 2099-12-10.", "After waiting a day, user signed off 2099-12-10.",
                  "Stopped waiting: sign-off given 2099-12-11", "Not urgent. Signed off by the user."):
            self.assertTrue(sc.signed_off(jobtext(notes=n)), n)

    def test_not_need_alternatives(self):
        Q = "Will you require visa sponsorship?"
        for a in ("Currently: no sponsorship required", "I will never need sponsorship", "I no longer need sponsorship",
                  "I do not currently require sponsorship"):
            self.assertIs(sc.needs_sponsorship(Q, a), False, a)
        self.assertIs(sc.needs_sponsorship(Q, "I will need it in 2101"), True)


class EasyApplyMore(EasyApply):
    def test_case_and_parse_details(self):
        self.assertEqual(self.ea(ats="LinkedIn")[0], [])
        self.assertEqual(self.ea(apply_url="https://www.LinkedIn.com/jobs/view/1")[0], [])
        f, _ = self.ea(score=6, applicants=None, applicants_premium='"Applicants (Easy Apply) 109, read 2099-12-12"')
        self.assertTrue(f and "109 applicants" in f[0], f)
        self.assertEqual(self.ea(notes="Employer site: none found. It has never been reposted.")[0], [])


class OrderMore(unittest.TestCase):
    def test_date_only_forms(self):
        t = lambda s: apply_order.tier({"posted": s}, ApplyOrder.NOW)
        for s in ("2099-12-12T00:00:00+0000", "2099-12-12T00:00Z", "2099-12-12T00:00:00.000Z"):
            self.assertEqual(t(s), 2, s)
        self.assertEqual(t("2099-12-12T00:00:30Z"), 1)


class MiscPins(unittest.TestCase):
    """Hard-negation words and stops, token class, window size."""

    def test_hard_negation_words(self):
        for w in ("Not yet", "The user has not", "The user hasn't", "We have not", "We haven't", "Never"):
            n = "%s, as of today, signed off by the user" % w
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)

    def test_hard_negation_stops(self):
        for n in ("Not yet tailored; signed off by the user 2099-12-10", "Not yet tailored! Signed off by the user",
                  "Not yet tailored\nSigned off by the user 2099-12-10", "Not yet tailored. Signed off by the user"):
            self.assertTrue(sc.signed_off(jobtext(notes=n)), n)

    def test_neg_pre_token_class_and_window(self):
        for n in ("waiting on the user’s sign-off given the cap", "waiting on a re-check sign-off given later",
                  "waiting on extraordinarily lengthy sign-off given"):
            self.assertFalse(sc.signed_off(jobtext(notes=n)), n)
        # only whitespace joins the words after the cue: brackets break the run
        self.assertTrue(sc.signed_off(jobtext(notes="Waiting on (the user) sign-off given")))


if __name__ == "__main__":
    unittest.main()
