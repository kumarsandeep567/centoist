"""attach_for_job / job_url_key: a fill must never attach another company's leftover tab."""
import os
import re
import unittest
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)

SRC = open(os.path.join(os.path.dirname(__file__), "..", "run", "_common.py"), encoding="utf-8").read()


def _load(calls, url="", sub=None, jobid=None, job_url=""):
    ns = {"_re": re, "SystemExit": SystemExit}
    exec("def job_url_key" + SRC.split("def job_url_key")[1], ns)
    ns["env"] = lambda name, default=None, required=False: {"SUB": sub, "JOB": jobid}.get(name) or default
    ns["job"] = lambda p: {"url": job_url}
    ns["attach"] = calls.append
    ns["page_info"] = lambda: {"url": url}
    return ns


class JobUrlKey(unittest.TestCase):
    def test_tokens(self):
        ns = _load([])
        k = ns["job_url_key"]
        self.assertEqual(k("https://acme.applytojob.com/apply/Qq1Ww2Ee3R/Software-Engineer-I"), "Qq1Ww2Ee3R")
        self.assertEqual(k("https://jobs.jobvite.com/acme/job/oAbc12x/apply?x=1"), "oAbc12x")
        self.assertEqual(k("https://example.com/careers/apply/"), "example.com/careers/apply")
        self.assertIsNone(k(""))


class AttachForJob(unittest.TestCase):
    J = "https://acme.applytojob.com/apply/Qq1Ww2Ee3R/Software-Engineer-I"

    def test_pins_to_the_job(self):
        calls = []
        ns = _load(calls, url=self.J, jobid="jobs/x.md", job_url=self.J)
        ns["attach_for_job"]("applytojob.com")
        self.assertEqual(calls, ["Qq1Ww2Ee3R"])

    def test_refuses_another_form(self):
        calls = []
        ns = _load(calls, url="https://other.applytojob.com/apply/Zz9Yy8Xx7W/X", jobid="jobs/x.md", job_url=self.J)
        with self.assertRaises(SystemExit):
            ns["attach_for_job"]("applytojob.com")

    def test_sub_and_no_job(self):
        calls = []
        _load(calls, sub="other.applytojob")["attach_for_job"]("applytojob.com")
        _load(calls)["attach_for_job"]("applytojob.com")
        self.assertEqual(calls, ["other.applytojob", "applytojob.com"])


if __name__ == "__main__":
    unittest.main()
