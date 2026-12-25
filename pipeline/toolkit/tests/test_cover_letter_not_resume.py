"""record_submit must not take a cover letter logged in uploads.jsonl as the resume sent."""
import datetime, json, os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import resume_archive as ra


def _log(rows):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "uploads.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return p


def _rows():
    now = datetime.datetime.now().astimezone()
    u = "https://job-boards.greenhouse.io/embed/job_app?for=examplecorp&token=4000000005"
    return [
        {"sha": "aaa", "file": "resumes/archive/aaa-Resume-Backend.pdf",
         "source": "resumes/archive/tailored/2099-12-22-example-corp/Resume-Backend.pdf",
         "time": (now - datetime.timedelta(hours=1)).isoformat(), "url": u},
        {"sha": "bbb", "file": "resumes/archive/bbb-Alex-Rivera-Cover-Letter.pdf",
         "source": "resumes/archive/cover-letters/2099-12-22-example-corp-software-engineer-backend/Alex-Rivera-Cover-Letter.pdf",
         "time": now.isoformat(), "url": u},
    ]


class CoverLetterNotResume(unittest.TestCase):
    def test_posting_upload_skips_cover_letter(self):
        with mock.patch.object(ra, "LOG", _log(_rows())):
            r = ra.find_posting_upload("https://job-boards.greenhouse.io/examplecorp/jobs/4000000005")
        self.assertEqual(r and r["sha"], "aaa")

    def test_host_upload_skips_cover_letter(self):
        with mock.patch.object(ra, "LOG", _log(_rows())):
            r = ra.find_upload("https://job-boards.greenhouse.io/embed/job_app?for=examplecorp&token=4000000005")
        self.assertEqual(r and r["sha"], "aaa")

    def test_is_resume(self):
        self.assertTrue(ra._is_resume({"source": "resumes/archive/tailored/x/Resume-Backend.pdf"}))
        self.assertTrue(ra._is_resume({"source": "resumes/archive/cover-letters/x/Alex-Rivera-Cover-Letter-and-Resume.pdf"}))
        self.assertFalse(ra._is_resume({"source": "resumes\\archive\\cover-letters\\x\\Alex-Rivera-Cover-Letter.pdf"}))


if __name__ == "__main__":
    unittest.main()
