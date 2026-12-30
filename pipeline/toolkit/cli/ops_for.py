"""Which site notes to read for a URL or host: the ops/ file and heading. No network.

    python -I -X utf8 toolkit/cli/ops_for.py [--show] <url-or-host> [<url-or-host> ...]
    python -I -X utf8 toolkit/cli/ops_for.py --list

ops/general.md is always listed first. Each other line is file:first-last: heading, so only those lines need
reading; --show prints them (general.md is never printed). A host counts only when it is a listed domain or a subdomain of it (never a
substring). Anything that is not a plain http(s) address (another scheme, a user name in the url) matches no vendor.
A company careers page is recognized by its gh_jid= or ashby_jid= query key when its host is not in the table and
looks public (a dotted name ending in a top-level domain: no IP address, localhost or single word).
"""
import os
import re
import sys
import urllib.parse

GENERAL = "ops/general.md"
UNKNOWN_FILE = "ops/other-ats.md"
UNKNOWN_NOTE = "no specific notes; read general.md and run toolkit/run/peek.py first"
USAGE = "usage: ops_for.py [--show] <url-or-host> [...] | --list"
PIPE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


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
# A str host also matches its subdomains; a compiled pattern must match the whole host. The path prefix is lower case
# and matches whole path segments.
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
    ("github.com", "/simplifyjobs", _FEEDS),
    ("raw.githubusercontent.com", "/simplifyjobs", _FEEDS),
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
_TLD = re.compile(r"[a-z]{2,}|xn--[a-z0-9-]+")           # never numeric, so no IPv4 spelling ends in one
_PRIVATE_TLDS = {"localhost", "localdomain", "local", "internal"}


def _parts(value):
    """(host, path, query) of a plain web address or a bare host, else None."""
    u = str(value or "").strip().strip("\"'").strip()
    if u.startswith("//"):                                   # an href without its scheme
        u = "https:" + u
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
    host = (s.hostname or "").removesuffix(".")               # DNS allows one trailing dot
    return (host, s.path, s.query) if _HOST.fullmatch(host) else None


def _matches(rule, host):
    if isinstance(rule, str):
        return host == rule or host.endswith("." + rule)
    return bool(rule.fullmatch(host))


def _under(path, prefix):
    return not prefix or path == prefix or path.startswith(prefix + "/")


def _public(host):
    """A dotted name ending in a public-looking top-level domain."""
    name, _, tld = host.rpartition(".")
    return bool(name) and bool(_TLD.fullmatch(tld)) and tld not in _PRIVATE_TLDS


def lookup(value):
    """[(file, heading), ...] for one url or host, without general.md. Empty when nothing is known about it."""
    parts = _parts(value)
    if not parts:
        return []
    host, path, query = parts
    for rule, prefix, targets in TABLE:
        if _matches(rule, host) and _under(path.lower(), prefix):
            return list(targets)
    if not _public(host):
        return []
    keys = urllib.parse.parse_qs(query)
    for key, targets in QUERY_KEYS:
        if key in keys:
            return list(targets)
    return []


def section(rel, heading):
    """(first line, last line, lines) of the section under a heading, or None. Line numbers count from 1. It ends
    before the next heading of the same or a higher level, or at the end of the file. Code fences hold no headings."""
    try:
        with open(os.path.join(PIPE, rel), encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except OSError:
        return None
    if lines[-1] == "":
        lines.pop()
    first, level, fenced = 0, 0, False
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else re.match(r"(#{1,6}) (.+)", line)
        if not m:
            continue
        if not first and m.group(2).strip() == heading:
            first, level = n, len(m.group(1))
        elif first and len(m.group(1)) <= level:
            return first, n - 1, lines[first - 1:n - 1]
    return (first, len(lines), lines[first - 1:]) if first else None


def report(value, show=False):
    """The printed lines for one argument."""
    shown = "".join(c if c.isprintable() else "?" for c in value)   # no terminal escapes from a pasted url
    out = [shown, "  " + GENERAL]
    found = lookup(value)
    if not found:
        return out + ["  %s: %s" % (UNKNOWN_FILE, UNKNOWN_NOTE)]
    for rel, heading in found:
        part = section(rel, heading)
        if not part:
            out.append("  %s: %s" % (rel, heading))
            continue
        first, last, lines = part
        out.append("  %s:%d-%d: %s" % (rel, first, last, heading))
        if show:
            out += lines
    return out


def table_lines():
    rows = [(r if isinstance(r, str) else "regex " + r.pattern, p, t) for r, p, t in TABLE]
    rows += [("?%s= (any other host)" % k, "", t) for k, t in QUERY_KEYS]
    return ["%s%s  %s: %s" % (host, prefix, f, h) for host, prefix, targets in rows for f, h in targets]


def main(argv):
    if argv == ["--list"]:
        print("\n".join(table_lines()))
        return 0
    args = [a for a in argv if a != "--show"]
    if not args or any(a.startswith("-") for a in args):
        print(USAGE)
        return 2
    for arg in args:
        print("\n".join(report(arg, show="--show" in argv)))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):                   # the notes hold non-ascii text; a console may not
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
