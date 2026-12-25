"""Flag postings where repeated low-code tool requirements outweigh programming signals. Leave the score unchanged."""
import re

LOW = re.compile(r"power\s*(?:platform|automate|apps)|copilot\s+studio|zapier|(?<!full\s)(?<!full-)stack\s*ai\b"
                 r"|make\.com|\bn8n\b|uipath"
                 r"|automation\s+anywhere|blue\s*prism|\bRPA\b|low[- ]code|no[- ]code|sharepoint|dataverse"
                 r"|logic\s+apps|workato|retool", re.I)
CODE = re.compile(r"\b(?:python|typescript|javascript|java|golang|rust|c\+\+|c#|\.net|node(?:\.js)?|(?-i:React)|react\.?js"
                  r"|sql|postgres\w*|rest(?:ful)?\s+apis?|graphql|microservices?|backend|back-end|kubernetes|docker"
                  r"|aws|gcp|terraform|ci/cd|distributed systems|system design|data structures|algorithms)(?!\w)", re.I)
MIN_HITS = 4
MIN_DISTINCT = 3


def _norm(s):
    return re.sub(r"\s+", " ", s.lower()).replace("-", " ")


def flag(jd):
    jd = jd or ""
    hits = [_norm(m.group(0)) for m in LOW.finditer(jd)]
    tools = list(dict.fromkeys(hits))
    code = len(CODE.findall(jd))
    if len(hits) < MIN_HITS or len(tools) < MIN_DISTINCT or 2 * len(hits) < code:
        return ""
    return ("LOW-CODE STACK (shadow heads-up, do NOT change the score): JD centers on %s (%d mentions vs %d code "
            "terms); none are in experience/" % (", ".join(tools[:6]), len(hits), code))
