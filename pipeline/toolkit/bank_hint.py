"""Flag banks by name or bank-specific posting language for review without changing the score."""
import re

NAME = re.compile(
    r"\bbank(?:s|ing)?\b|\bbanc(?:orp|shares)\b|\bbancorporation\b|credit union|savings (?:bank|and loan)|trust company"
    r"|jp ?morgan|\bchase\b|wells fargo|\bciti(?:group|bank)?\b|goldman sachs|morgan stanley|\bbny\b|state street"
    r"|northern trust|capital one|\bpnc\b|truist|fifth third|keycorp|\bkeybank\b|regions financial|huntington(?! ingalls)"
    r"|m&t\b|citizens financial|santander|\bhsbc\b|barclays|\btd (?:bank|securities)\b|\bbmo\b|\bally\b|discover financial"
    r"|american express|synchrony(?! systems)|charles schwab|\busaa\b|navy federal|first citizens|comerica|zions|webster|\bubs\b"
    r"|deutsche bank|bnp paribas|mufg|mizuho|nomura|royal bank|rbc\b|scotiabank|cibc|fannie mae|freddie mac"
    r"|federal reserve|federal home loan", re.I)
JD = re.compile(r"\bmember fdic\b|\bbank holding company\b|\bfederally chartered (?:bank|savings)\b|\bnational association\b"
                r"(?=[^.]{0,40}\bbank\b)", re.I)
# names the NAME pattern would catch that are not banks
NOT_BANK = re.compile(r"\bfood bank\b|\bblood bank\b|\bdata ?bank\b|\bseed bank\b|\bbank(?:rate|ruptcy)\b|chase (?:design|corp)\b"
                      r"|\bally (?:health|ai)\b", re.I)

HEADS_UP = "BANK: check the work-authorization requirements"


def flag(company, jd=""):
    import profile as _profile
    if _profile.needs_sponsorship() is not True:
        return ""
    c = company or ""
    if c and NOT_BANK.search(c):
        return ""
    if c and NAME.search(c):
        return HEADS_UP
    if jd and JD.search(jd):
        return HEADS_UP
    return ""
