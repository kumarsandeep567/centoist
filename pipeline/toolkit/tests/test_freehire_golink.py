"""freehire rows can carry an empty `url` and only a go-link `apply_url` (a 302 to the employer's ATS page),
which would leave the job file's url blank and blind the url dedup. fh_resolve() follows one redirect hop; it must
not touch other urls and must return the go-link unchanged when the request fails."""
import os
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "cli"))
sys.path.insert(0, os.path.join(HERE, ".."))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import net_guard  # noqa: E402
import boards_common as bc  # noqa: E402

GO = "https://freehire.me/api/v1/go/machine-learning-engineer-acme-a1b2c3d4?src=web"


class _Opener:
    def __init__(self, exc):
        self.exc = exc

    def open(self, *a, **k):
        raise self.exc


class FreehireGoLink(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(bc.urllib.request, "build_opener",
                              side_effect=AssertionError("fh_resolve must use net_guard.opener"))
        p.start()
        self.addCleanup(p.stop)

    def test_redirect_is_followed_and_utm_dropped(self):
        e = urllib.error.HTTPError(GO, 302, "Found",
                                   {"Location": "https://job-boards.greenhouse.io/acmeai/jobs/4600000007?utm_source=freehire.me"}, None)
        with mock.patch.object(net_guard, "opener", return_value=_Opener(e)):
            self.assertEqual(bc.fh_resolve(GO), "https://job-boards.greenhouse.io/acmeai/jobs/4600000007")

    def test_failure_keeps_the_golink(self):
        with mock.patch.object(net_guard, "opener", return_value=_Opener(OSError("down"))):
            self.assertEqual(bc.fh_resolve(GO), GO)

    def test_other_urls_untouched_without_a_request(self):
        with mock.patch.object(net_guard, "opener", side_effect=AssertionError("no request")):
            self.assertEqual(bc.fh_resolve("https://jobs.lever.co/acme/1"), "https://jobs.lever.co/acme/1")
            self.assertEqual(bc.fh_resolve(""), "")

    def test_golink_pattern(self):
        self.assertTrue(bc.FH_GO.match(GO))
        self.assertFalse(bc.FH_GO.match("https://freehire.me/jobs/x"))


if __name__ == "__main__":
    unittest.main()
