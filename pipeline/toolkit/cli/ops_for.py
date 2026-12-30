"""Which site notes to read for a URL or host: the ops/ file and heading. No network.

    python -I -X utf8 toolkit/cli/ops_for.py <url-or-host> [<url-or-host> ...]
    python -I -X utf8 toolkit/cli/ops_for.py --list

ops/general.md is always listed first. A host counts only when it is a listed domain or a subdomain of it (never a
substring). Anything that is not a plain http(s) address (another scheme, a user name in the url) matches no vendor.
A company careers page is recognized by its gh_jid= or ashby_jid= query key when its host is not in the table.
"""
import re
import sys
import urllib.parse

GENERAL = "ops/general.md"
UNKNOWN_FILE = "ops/other-ats.md"
UNKNOWN_NOTE = "no specific notes; read general.md and run toolkit/run/peek.py first"
USAGE = "usage: ops_for.py <url-or-host> [...] | --list"


def _other(heading):
    return [(UNKNOWN_FILE, heading)]


_DISCOVERY = "ops/discovery-sources.md"
_FEEDS = [(_DISCOVERY, "freehire, VC boards, Simplify, and YC")]
_YC = _other("Work at a Startup (YC)")
_ORACLE = [("ops/oracle.md", "Oracle Cloud HCM")]
_GREENHOUSE = [("ops/greenhouse.md", "Greenhouse")]
_ASHBY = [("ops/ashby.md", "Ashby")]
_SF = _other("SAP SuccessFactors")

# (host, path prefix, targets), first match wins: put a narrower host above its parent domain.
# A str host also matches its subdomains; a compiled pattern must match the whole host. The path prefix is lower case.
TABLE = [
    ("myworkdayjobs.com", "", [("ops/workday.md", "Workday")]),
    ("myworkdaysite.com", "", [("ops/workday.md", "Workday")]),
    ("greenhouse.io", "", _GREENHOUSE),
    ("grnh.se", "", _GREENHOUSE),
    ("ashbyhq.com", "", _ASHBY),
    ("lever.co", "", [("ops/lever.md", "Lever")]),
    (re.compile(r"(?:[a-z0-9-]+\.)+fa(?:\.[a-z0-9-]+)*\.oraclecloud\.com"), "", _ORACLE),
    ("ars2.equest.com", "", _ORACLE),
    ("taleo.net", "", [("ops/taleo.md", "Taleo")]),
    ("smartrecruiters.com", "", [("ops/smartrecruiters.md", "SmartRecruiters")]),
    ("linkedin.com", "", [("ops/linkedin.md", "LinkedIn")]),
    ("lnkd.in", "", [("ops/linkedin.md", "LinkedIn")]),
    ("wellfound.com", "", [(_DISCOVERY, "Wellfound")]),
    ("dice.com", "", [(_DISCOVERY, "Dice")]),
    ("freehire.me", "", _FEEDS),
    ("jobs.sequoiacap.com", "", _FEEDS),
    ("jobs.a16z.com", "", _FEEDS),
    ("github.com", "/simplifyjobs/", _FEEDS),
    ("raw.githubusercontent.com", "/simplifyjobs/", _FEEDS),
    ("ycombinator.com", "", _FEEDS + _YC),
    ("workatastartup.com", "", _YC + _FEEDS),
    ("mail.google.com", "", [("ops/services.md", "Gmail verification codes and links")]),
    ("calendar.google.com", "", [("ops/services.md", "Google Calendar reminders")]),
    ("api.telegram.org", "", [("ops/services.md", "Telegram bridge and digest alerts")]),
    ("icims.com", "", _other("iCIMS")),
    ("applytojob.com", "", _other("JazzHR")),
    ("app.jazz.co", "", _other("JazzHR")),
    ("jobvite.com", "", _other("Jobvite (`jobs.jobvite.com`)")),
    ("talemetry.com", "", _other("Jobvite Talemetry (`apply.talemetry.com`)")),
    ("paycomonline.net", "", _other("Paycom")),
    ("paylocity.com", "", _other("Paylocity")),
    ("myjobs.adp.com", "", _other("ADP myjobs (`myjobs.adp.com/<company>/cx/...`)")),
    ("tcs.adp.com", "", _other("ADP WOTC (`tcs.adp.com/txcs-ui/taxcredits/...`)")),
    ("adp.com", "", _other("ADP")),
    ("phenompro.com", "", _other("Phenom")),
    ("ats.rippling.com", "", _other("Rippling")),
    ("api.rippling.com", "", _other("Rippling")),
    ("avature.net", "", _other("Avature")),
    ("eightfold.ai", "", _other("Eightfold")),
    ("dayforcehcm.com", "", _other("Dayforce")),
    ("successfactors.com", "", _SF),
    ("successfactors.eu", "", _SF),
    ("sapsf.com", "", _SF),
    ("sapsf.eu", "", _SF),
    ("ns2cloud.com", "", _SF),
    ("jobs2web.com", "", _SF),
    ("workable.com", "", _other("Workable")),
    ("clearcompany.com", "", _other("ClearCompany")),
    ("hrmdirect.com", "", _other("ClearCompany")),
    ("jobs.gem.com", "", _other("Gem")),
    ("ultipro.com", "", _other("UKG / UltiPro")),
    ("amazon.jobs", "", _other("amazon.jobs")),
    ("pinpointhq.com", "", _other("Pinpoint")),
    ("app.dover.com", "", _other("Dover")),
    ("recruitingbypaycor.com", "", _other("Paycor Recruiting")),
    ("bamboohr.com", "", _other("BambooHR")),
    ("breezy.hr", "", _other("Breezy HR")),
    ("comeet.com", "", _other("Comeet")),
    ("comeet.co", "", _other("Comeet")),
    ("people-jobs.com", "", _other("Revolut People")),
    ("revolutpeople.com", "", _other("Revolut People")),
    ("applicantpro.com", "", _other("ApplicantPro / isolved")),
    ("isolvedhire.com", "", _other("ApplicantPro / isolved")),
    ("teamtailor.com", "", _other("Teamtailor")),
    ("keka.com", "", _other("Keka")),
    ("hirebridge.com", "", _other("Hirebridge")),
    ("gohire.io", "", _other("GoHire")),
    (re.compile(r"(?:[a-z0-9-]+\.)*zohorecruit\.(?:com|eu|in|com\.au)"), "", _other("Zoho Recruit")),
    ("careers.hibob.com", "", _other("HiBob")),
    ("paradox.ai", "", _other('Paradox "Olivia" chat')),
    ("notion.site", "", _other("Notion forms")),
    ("appone.com", "", _other("AppOne")),
    ("inforcloudsuite.com", "", _other("Infor CloudSuite HCM")),
]
# Company careers pages that embed a vendor's form: only for hosts the table does not know.
QUERY_KEYS = [("gh_jid", _GREENHOUSE), ("ashby_jid", _ASHBY)]

_HOST = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*")


def _parts(value):
    """(host, path, query) of a plain web address or a bare host, else None."""
    u = str(value or "").strip().strip("\"'").strip()
    if "://" not in u:
        if re.match(r"[a-z][a-z0-9+.-]*:(?!\d)", u, re.I):   # javascript:, data:, mailto: (host:443 is not one)
            return None
        u = "https://" + u
    try:
        s = urllib.parse.urlsplit(u)
        s.port                                              # raises on a port that is not a number
    except ValueError:
        return None
    if s.scheme.lower() not in ("http", "https") or s.username is not None or s.password is not None:
        return None
    host = (s.hostname or "").rstrip(".")
    return (host, s.path, s.query) if _HOST.fullmatch(host) else None


def _matches(rule, host):
    if isinstance(rule, str):
        return host == rule or host.endswith("." + rule)
    return bool(rule.fullmatch(host))


def lookup(value):
    """[(file, heading), ...] for one url or host, without general.md. Empty when nothing is known about it."""
    parts = _parts(value)
    if not parts:
        return []
    host, path, query = parts
    for rule, prefix, targets in TABLE:
        if _matches(rule, host) and path.lower().startswith(prefix):
            return list(targets)
    keys = urllib.parse.parse_qs(query)
    for key, targets in QUERY_KEYS:
        if key in keys:
            return list(targets)
    return []


def report(value):
    """The printed lines for one argument."""
    shown = "".join(c if c.isprintable() else "?" for c in value)   # no terminal escapes from a pasted url
    found = lookup(value) or [(UNKNOWN_FILE, UNKNOWN_NOTE)]
    return [shown, "  " + GENERAL] + ["  %s: %s" % t for t in found]


def table_lines():
    rows = [(r if isinstance(r, str) else "regex " + r.pattern, p, t) for r, p, t in TABLE]
    rows += [("?%s= (any other host)" % k, "", t) for k, t in QUERY_KEYS]
    return ["%s%s  %s: %s" % (host, prefix, f, h) for host, prefix, targets in rows for f, h in targets]


def main(argv):
    if argv == ["--list"]:
        print("\n".join(table_lines()))
        return 0
    if not argv or any(a.startswith("-") for a in argv):
        print(USAGE)
        return 2
    for arg in argv:
        print("\n".join(report(arg)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
