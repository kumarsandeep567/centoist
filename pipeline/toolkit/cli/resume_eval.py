"""Score a resume against the JDs of roles we applied to, per track. No browser.

    python -I -X utf8 toolkit/cli/resume_eval.py pools [--since YYYY-MM-DD]
    python -I -X utf8 toolkit/cli/resume_eval.py parse TRACK | PATH.pdf
    python -I -X utf8 toolkit/cli/resume_eval.py cover TRACK | PATH.pdf [--track TRACK] [--since DATE] [--all]
    python -I -X utf8 toolkit/cli/resume_eval.py sample OUT_DIR [--n 10] [--track ...] [--seed 1]
    python -I -X utf8 toolkit/cli/resume_eval.py report OUT_DIR
    python -I -X utf8 toolkit/cli/resume_eval.py pick OUT_DIR [jobs/FILE.md ...] [--track TRACK] [--seed 1] [--use TRACK=PDF]
    python -I -X utf8 toolkit/cli/resume_eval.py pick-apply OUT_DIR [--write]
    python -I -X utf8 toolkit/cli/resume_eval.py kw jobs/FILE.md ... [--resume TRACK|PDF] [-v] [--write]

Pools group applied roles by the first matching track_title_rules pattern, falling back to the job's resume.
--all adds found / ready_to_fill files scored 6+. A track name means that track's current PDF.
parse / cover archive it and print its version hash. `parse` shows what an ATS text extractor sees.
`cover` is deterministic keyword coverage (required vs preferred JD sections). `sample` writes blind JD files for
the recruiter-screen subagent (outcomes go in a separate key file); `report` joins its results/*.json with the
outcomes. Run the same `sample` dir for an old and a new resume so the comparison is on identical JDs.

`pick` is the resume check before upload (modes/triage.md -> Resume choice): it writes the batch's JDs plus each track's
current resume as resume-<label>.txt (labels shuffled; key.json maps them) for one blind subagent with
prompts/resume_pick.md. `pick-apply` reads results/pick.json and keeps the default resume (title rule, else
the job's resume) unless another wins by OVERRIDE_GAP fit points or the default has a knockout the winner does
not, or leads by 1 point and matches 2+ more required JD keywords word for word (keyword match is a
scoring method alongside the blind fit). --write sets resume: and resume_check: (fits + keyword counts per resume) on
each job file, plus keyword_check: (below) for the chosen resume, prefixed LOW under 60% literal coverage.

`kw` is the literal keyword check (a cheap LLM or keyword-matching ATS reads the JD's exact words,
not meaning, and the blind pick only judges meaning). For each JD skill: ok (the JD's own wording is in the resume
text), wording (the skill is there under other words: JD 'K8s', resume 'Kubernetes'), or missing; plus hidden
characters in the PDF text layer (U+200B from a Docs export) and years asked vs shown. It only flags: reword or
surface what the resume already has, never add a skill. --write sets keyword_check: on the job file.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import tempfile
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import resume_archive as ra
import profile as _profile
import jobfiles
import prompt_fence  # fence the JD in blind pick / sample files (#9)
JOBS = os.path.join(HERE, "..", "..", "jobs")
APPLIED = {"submitted", "interviewing", "rejected"}


# (name, regex). Case-insensitive unless the regex starts with (?-i).
SKILLS = [
    ("Python", r"\bpython\b"), ("TypeScript", r"\btypescript\b|\bts\b(?=[,/ ])"), ("JavaScript", r"\bjavascript\b|\bnode\.?js\b"),
    ("Node.js", r"\bnode(\.?js)?\b"), ("Java", r"\bjava\b(?!script)"),
    # Go only in a code context ("Go beyond", "Go to market" are not the language); "Go." / "Go:" at end of line count
    ("Go", r"(?-i:\bGo\b)(?=\s*(?:[,/;)]|$|[.:](?:\s|$)|\s(?:and|or|services?|microservices|code|backend|programming|developers?"
           r"|engineers?|lang|experience|\()))|\bgolang\b"),
    ("Rust", r"\brust\b"), ("C++", r"c\+\+"), ("C#", r"c#|asp\.net|(?<![\w])\.net\b"), ("Scala", r"\bscala\b"),
    # not "example.net"; Rails only as the framework ("Ruby on Rails", "Rails, Django"), not "payment / international rails"
    ("Ruby/Rails", r"\bruby\b|(?-i:\bRails\b)"),
    ("PHP", r"\bphp\b"), ("Kotlin", r"\bkotlin\b"), ("Swift/iOS", r"(?-i:\bSwift(UI)?\b)|(?-i:\biOS\b)"), ("Android", r"\bandroid\b"),
    ("Salesforce", r"salesforce|\bapex\b"), ("SAP", r"(?-i:\bSAP\b)"), ("SQL", r"\bsql\b"), ("Bash/shell", r"\bbash\b|\bshell script"),
    # React: not the verb ("react quickly", "react to incidents"); a capitalized "React to build ..." stays the framework
    ("React", r"(?-i:\bReact\b)(?!\s+(?:quickly|fast|swiftly|promptly|calmly|accordingly|appropriately))|"
              r"\breact\b(?!\s+(?:to|quickly|fast|swiftly|promptly|calmly|accordingly|appropriately)\b)"), ("Next.js", r"\bnext\.?js\b"), ("Vue/Angular", r"\bvue\b|\bangular\b"),
    ("FastAPI", r"\bfastapi\b"), ("Django/Flask", r"\bdjango\b|\bflask\b"), ("Spring", r"\bspring( boot)?\b(?!\s+(?:20\d\d|'?\d\d\b|semester|term|quarter|health|break|and (?:summer|fall|winter)))"),
    # REST only as capitals, RESTful, "rest api", "Django Rest Framework" or a listed "Rest," / "Rest/SOAP"
    # (excludes "the rest of the team", "rest assured", "PTO for rest")
    ("REST APIs", r"(?-i:\bREST(ful)?\b)|\brestful\b|\brest[- ]?(?:apis?|based|services?|endpoints?|interfaces?|framework)\b"
                  r"|(?-i:\bRest\b)(?=\s*[/,](?!\s*(?:Relax|Recharge|relax|recharge)))|\bapis?\b"), ("GraphQL", r"\bgraphql\b"), ("gRPC", r"\bgrpc\b"),
    ("microservices", r"micro-?services?"), ("distributed systems", r"distributed systems?"),
    ("system design", r"system design|architect(ure|ing) (scalable|systems)"),
    ("AWS", r"\baws\b|amazon web services"), ("GCP", r"\bgcp\b|google cloud"), ("Azure", r"\bazure\b"),
    ("SageMaker", r"sagemaker"), ("Bedrock", r"\b(?:aws|amazon)[ \t]+bedrock\b|\bbedrock[ \t]+(?:agents?|models?|runtime|knowledge bases?|guardrails?|api)\b"), ("Lambda", r"\blambda\b"), ("SQS/SNS", r"\bsqs\b|\bsns\b"),
    ("Docker", r"\bdocker\b|container"), ("Kubernetes", r"kubernetes|\bk8s\b|\beks\b|\bgke\b"),
    ("Terraform/IaC", r"terraform|pulumi|infrastructure[- ]as[- ]code|\biac\b|cloudformation|\bcdk\b"),
    ("CI/CD", r"ci/cd|\bci\b|continuous (integration|deployment)|github actions|jenkins"),
    ("Linux", r"\blinux\b|\bunix\b"), ("Kafka", r"\bkafka\b"), ("RabbitMQ/queues", r"rabbitmq|message queue|pub/?sub"),
    # Databricks kept separate from Spark so a marketplace mention doesn't show up as a required 'Spark' miss
    ("Spark", r"\bspark\b|pyspark"), ("Databricks", r"\bdatabricks\b"), ("Airflow", r"\bairflow\b|dagster|prefect"), ("dbt", r"\bdbt\b"),
    ("ETL/data pipelines", r"\betl\b|\belt\b|data pipelines?|data lineage"), ("Snowflake/BigQuery", r"snowflake|bigquery|redshift"),
    ("PostgreSQL", r"postgres"), ("MySQL", r"mysql"), ("MongoDB/NoSQL", r"mongo|nosql|dynamodb|cassandra"),
    ("Redis", r"\bredis\b"), ("Elasticsearch/OpenSearch", r"elasticsearch|opensearch"),
    ("vector DB", r"vector (db|database|store|search)|pinecone|pgvector|faiss|weaviate|qdrant|milvus|chroma"),
    ("observability", r"observability|prometheus|grafana|datadog|opentelemetry|monitoring"),
    ("PyTorch", r"pytorch|\btorch\b"), ("TensorFlow/JAX", r"tensorflow|\bkeras\b|\bjax\b"),
    ("HuggingFace", r"hugging ?face|transformers library"), ("scikit-learn", r"scikit|sklearn"),
    ("LLMs", r"\bllms?\b|large language models?|foundation models?|\bgpt|claude|gemini"),
    ("RAG", r"\brag\b|retrieval[- ]augmented"), ("agents", r"\bagent(s|ic)?\b"), ("MCP", r"\bmcp\b|model context protocol"),
    # LangGraph kept separate from LangChain so each surfaces independently
    ("LangChain", r"langchain|llamaindex|llama index"), ("LangGraph", r"langgraph"), ("prompt engineering", r"\bprompt(s|ing|ed)?\b|promptfoo"),  # not "promptly"
    ("fine-tuning", r"fine-?tun|\blora\b|\bpeft\b|\brlhf\b|\bsft\b|post-?training"),
    ("evals", r"\bevals?\b|evaluation (framework|harness|pipeline)s?|llm-as-a-judge"),
    ("embeddings", r"embedding"), ("NLP", r"\bnlp\b|natural language processing"),
    ("computer vision", r"computer vision|\bvlms?\b|vision[- ]language|image (classification|recognition)"),
    ("speech/voice", r"\bspeech\b|\bvoice\b|\basr\b|\btts\b|\bstt\b"),
    ("recommendation/ranking", r"recommend(ation|er)|ranking|personaliz"),
    ("MLOps", r"mlops|ml ?flow|model (serving|deployment|monitoring)|kubeflow|weights ?& ?biases|\bw&b\b"),
    ("inference/serving", r"inference|vllm|triton|tensorrt|\bonnx\b|model serving"),
    ("GPU/CUDA", r"\bgpus?\b|\bcuda\b"), ("statistics/A-B", r"\bstatistic|\ba ?[/ ] ?b test|experimentation"),  # _norm turns a/b into "a b"
    ("testing", r"unit test|integration test|\btdd\b|pytest|test(ing)? (frameworks?|automation)"),
    ("security/auth", r"\boauth\b|\bsso\b|\bsaml\b|authentication|\biam\b"),
    ("customer-facing", r"customer[- ]facing|client[- ]facing|work(ing)? (directly )?with customers|stakeholders"),
    ("startup", r"start-?up|early[- ]stage|0 to 1|zero to one"),
    # Notion only capitalized ("the notion that" is not the tool)
    ("knowledge graphs", r"knowledge[- ]graphs?|graph (databases?|db)|\bneo4j\b|\bcypher\b|graph ?rag"),
    ("Jira", r"\bjira\b"), ("Notion", r"(?-i:\bNotion\b)"), ("Figma", r"\bfigma\b"),
]
# a non-string entry is a ready matcher with search / finditer
SKILLS = [(n, p if not isinstance(p, str) else
           re.compile(p[5:] if p.startswith("(?-i)") else p, 0 if p.startswith("(?-i)") else re.I)) for n, p in SKILLS]

# "Desired Skills:" counts as preferred, not required
HEAD_PREF = re.compile(r"nice to have|preferred|desired|bonus|plus|great if|ideal(ly)?|stand out|extra credit|not required", re.I)
HEAD_REQ = re.compile(r"requirement|qualification|what you(['’]ll)? (bring|need)|you (have|bring|are|might be)|must[- ]have|"
                      r"minimum|basic|looking for|about you|who you are|what we need|skills|experience|ideal candidate", re.I)
HEAD_OTHER = re.compile(r"benefit|perks|about (us|the company)$|compensation|salary|what we offer|equal "
                        r"opportunity|why (join|work)|our (values|mission)|life at|location|pay range|eeo", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*years?", re.I)


def track(title, resume=None):
    """Pool and blind-pick preference, with no implicit title categories."""
    return _profile.title_track(title) or _profile.field_track(resume) or ""


def read_job(path):
    txt = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n", txt, re.S)
    fm = {}
    for line in (m.group(1) if m else "").split("\n"):   # \n only, as in jobfiles.frontmatter (#5)
        k, _, v = line.partition(":")
        fm[k.strip()] = v.strip().strip('"')
    jd = jobfiles.jd_text(txt)
    fm["jd"] = jd.strip()
    fm["file"] = os.path.basename(path)
    fm["track"] = track(fm.get("title"), fm.get("resume"))
    try:
        fm["score"] = int(fm.get("score") or 0)
    except ValueError:
        fm["score"] = 0
    return fm


def load_pool(tracks=None, since=None, include_unapplied=False):
    out = []
    for p in sorted(glob.glob(os.path.join(JOBS, "**", "*.md"), recursive=True)):
        j = read_job(p)
        ok = j.get("status") in APPLIED or (include_unapplied and j.get("status") in ("found", "ready_to_fill") and j["score"] >= 6)
        if not ok or len(j["jd"]) < 300:
            continue
        if tracks and j["track"] not in tracks:
            continue
        if since and (j.get("found") or "")[:10] < since:
            continue
        out.append(j)
    return out


DATA_URI = re.compile(r"data:[\w.+-]+/[\w.+-]+;base64,[A-Za-z0-9+/=]+")
_LABEL = re.compile(r"^([^:]{2,40}):\s*(\S.*)$")                       # "Location: Remote", "Nice to have: Kafka"
_SOFT_LINE = re.compile(r"\b(a plus|nice[- ]to[- ]have|preferred|bonus|desired)\b", re.I)


def sections(jd):
    """Yield (kind, line) with kind in req / pref / other / none, from the JD's short header lines.
    A heading ends with ':' or names no lexicon skill and no years, and is still yielded; a 'Label: value' line keeps
    the current section mode."""
    kind = "none"
    # strip embedded data: URIs (base64 text holds '+', which would false-match 'C++')
    jd = DATA_URI.sub(" ", jd or "")
    for line in jd.splitlines():
        s = line.strip()
        if not s:
            continue
        if len(s) < 70 and not s.endswith((".", ";")) and not s.startswith(("-", "*", "•")):
            lab = _LABEL.match(s)
            if lab and not s.endswith(":"):
                l = lab.group(1)
                if HEAD_OTHER.search(l) and not re.search(r"locat", l, re.I):
                    kind = "other"        # "Salary Range: $85,000 - 95,000": the EEO / benefits tail follows
                yield ("other" if HEAD_OTHER.search(l) else "pref" if HEAD_PREF.search(l) else
                       "req" if HEAD_REQ.search(l) and (kind == "none" or re.search(r"requir|must|minimum|basic", l, re.I))
                       else kind), s
                continue
            if s.endswith(":") or not (YEARS.search(s) or any(rx.search(s) for _, rx in SKILLS)):
                if HEAD_OTHER.search(s):
                    kind = "other"
                elif HEAD_PREF.search(s):
                    kind = "pref"
                elif HEAD_REQ.search(s):
                    kind = "req"
                yield kind, s
                continue
            if kind != "other" and _SOFT_LINE.search(s):
                yield "pref", s           # "Kafka experience is a plus": this line only, the mode stays
                continue
        yield kind, s


LANGS = {"Python", "TypeScript", "JavaScript", "Node.js", "Java", "Go", "Rust", "C++", "C#", "Scala", "Ruby/Rails",
         "PHP", "Kotlin"}
CLOUDS = {"AWS", "GCP", "Azure"}
EITHER = re.compile(r"\bor\b|one or more|at least one|such as|e\.g\.|similar|any of|and/or|\betc\b", re.I)

# Transferable skills: a required JD skill the resume lacks but whose neighbour it shows is 'transfer'; it counts by
# meaning, is never a gap, cap or skip (triage dips the score by 1 when a required line stresses the tool), and is
# listed so the user knows the JD's word is not on the resume (a tailored copy adds it only when experience/ shows it).
TRANSFER = {
    "JavaScript": {"TypeScript", "Node.js"}, "TypeScript": {"JavaScript"}, "Node.js": {"JavaScript", "TypeScript"},
    "AWS": {"GCP", "Azure"}, "GCP": {"AWS", "Azure"}, "Azure": {"AWS", "GCP"},
    "MySQL": {"PostgreSQL"}, "PostgreSQL": {"MySQL"}, "Vue/Angular": {"React"}, "Next.js": {"React"},
    "React": {"Vue/Angular"}, "Kafka": {"SQS/SNS", "RabbitMQ/queues"}, "RabbitMQ/queues": {"SQS/SNS", "Kafka"},
    "TensorFlow/JAX": {"PyTorch"}, "PyTorch": {"TensorFlow/JAX"}, "Django/Flask": {"FastAPI"}, "FastAPI": {"Django/Flask"},
    "Elasticsearch/OpenSearch": {"vector DB"}, "Snowflake/BigQuery": {"PostgreSQL"}, "Spring": {"Java"},
}
# Core stack: a primary language / framework / platform required by the JD, missing from the resume (Skills line
# included), with no transferable neighbour and not in skills.md (coursework-only rows do not count).
# Produces a heads-up plus a score dip of 1, or 2 when stressed (years, 'strong' / 'expert' / 'must' / 'production');
# never a cap, never a skip by itself.
CORE = {"Go", "Rust", "C++", "C#", "Scala", "Ruby/Rails", "PHP", "Kotlin", "Java", "Swift/iOS", "Android"}
# A line that offers alternatives ("Rails, .NET (C#), or Node.js", "any backend language, e.g. C#, Java") and names
# one the resume has is not a core gap for the others (same category only: React is not an alternative to C#)
ALT_GROUPS = [LANGS, CLOUDS, {"Django/Flask", "FastAPI", "Spring", "Ruby/Rails", "Node.js", "C#", "PHP"},
              {"React", "Vue/Angular", "Next.js"}, {"Swift/iOS", "Android", "Kotlin"}, {"PostgreSQL", "MySQL"}]
SOFT = re.compile(r"[^.;:]*?\b(is a plus|a plus|nice to have|preferred|beneficial|bonus|desired|helpful)\b", re.I)


# An optional floor for reported experience. Otherwise use the rounded resume date sum.
STATED_YEARS = _profile.setting("stated_years")


def stated_years(date_years):
    return max(STATED_YEARS, round(date_years)) if STATED_YEARS is not None else round(date_years)


STRESS = re.compile(r"\d\s*\+?\s*(years?|yrs)|\bstrong\b|expert|proficien|\bdeep\b|\bmust\b|production[- ]?(level|grade)?"
                    r"|extensive|hands[- ]on|advanced", re.I)


def jd_terms(jd, have=frozenset()):
    """{skill: 'req' | 'pref' | 'none'} and the smallest years number in a requirement line.
    In a "Python, Java or Go" line the resume needs one of the group, so the rest are not counted."""
    found, years = {}, []
    rank = {"req": 3, "none": 2, "pref": 1}
    for kind, s in sections(jd):
        if kind == "other":
            continue
        hits = {n for n, rx in SKILLS if rx.search(s)}
        if EITHER.search(s):
            for group in (LANGS, CLOUDS):
                g = hits & group
                if len(g) > 1 and g & have:
                    hits -= g - have
        for n in hits:
            if rank[kind] > rank.get(found.get(n), 0):
                found[n] = kind
        if kind in ("req", "none"):
            for m in YEARS.finditer(s):
                y = int(m.group(1))
                if 0 < y <= 15 and re.search(r"experience|engineer|develop|build|python|production|software", s, re.I):
                    years.append(y)
    return found, (min(years) if years else None)


# Invisible characters a doc editor leaves in the PDF text layer (e.g. U+200B after job titles or school names).
# A literal keyword matcher treats "Springfield​" and "Springfield" as distinct tokens.
HIDDEN = re.compile("[​‌‍⁠﻿­]")


def _norm(s):
    s = HIDDEN.sub("", s).lower()
    s = re.sub(r"[\-‐-―/_]", " ", s)
    return re.sub(r"\s+", " ", s)


def _literal(phrase, text_norm, open_end=False):
    """Is the JD's own wording in the resume text? Case, hyphens / slashes and a plural 's' are ignored (most keyword
    matchers do that); short tokens (Go, CI, SQL) need whole-word matches, longer ones may take a suffix
    (JD 'container' matches resume 'containerized')."""
    p = _norm(phrase).strip()
    if not p:
        return True
    stem = re.escape(p[:-1] if len(p) > 3 and p.endswith("s") and not p.endswith("ss") else p)
    # a suffix, then a word end (an open prefix would let 'Redis' match 'redirect', 'evals' 'evaluate' and
    # 'React' 'reactive'). open_end: the JD form is itself a fragment the lexicon cut from a longer JD word ('Postgres'
    # of 'PostgreSQL', 'personaliz', 'container' of 'containerized'), so it stays an open prefix.
    if len(p) >= 5:
        # ql / db: JD 'Postgres' is satisfied by resume 'PostgreSQL', 'Mongo' by 'MongoDB'
        tail = "" if open_end else r"(?:s|es|ed|d|ing|ized?|ization|ment|ments)?(?:ql|db)?(?![a-z0-9])"
    else:
        tail = r"s?(?![a-z0-9])"
    return re.search(r"(?<![a-z0-9])" + stem + tail, text_norm) is not None


def rx_of(name):
    return next(rx for n, rx in SKILLS if n == name)


def _bullets_only(text):
    """The resume text without its Skills section (the block from a SKILL heading to the next all-caps heading, or
    the end). A resume with no Skills heading is returned whole, so nothing is flagged."""
    lines = text.splitlines()
    out, skip = [], False
    for ln in lines:
        st = ln.strip()
        if re.match(r"^SKILL", st):
            skip = True; continue
        if skip and re.match(r"^[A-Z][A-Z &]{4,}$", st):
            skip = False
        if not skip:
            out.append(ln)
    return chr(10).join(out)


def keyword_check(jd, resume_raw):
    """Literal keyword coverage of one JD by one resume, as a cheap ATS / keyword filter would see it.
    Per lexicon skill the JD names: 'ok' (every JD wording appears in the resume), 'wording' (the skill is on the
    resume under other words, e.g. JD 'K8s' vs resume 'Kubernetes', or JD 'Django' vs resume 'Flask'), 'missing'.
    Flags only: suggestions may reword what the resume already shows, never add a skill (modes/retro.md -> Resume retro)."""
    hidden = collections.Counter(f"U+{ord(c):04X}" for c in HIDDEN.findall(resume_raw))
    clean = HIDDEN.sub("", resume_raw)
    have = resume_skills(clean)
    terms, years = jd_terms(jd, have)
    tn = _norm(clean)
    forms = collections.defaultdict(set)
    frag = collections.defaultdict(set)      # forms that end inside a longer JD word (see _literal open_end)
    line_of, stressed = {}, set()
    for kind, s in sections(jd):
        if kind == "other":
            continue
        for n, rx in SKILLS:
            if n in terms:
                hit = [m.group(0).strip() for m in rx.finditer(s) if m.group(0).strip()]
                forms[n].update(hit)
                frag[n].update(m.group(0).strip() for m in rx.finditer(s)
                               if m.group(0).strip() and s[m.end():m.end() + 1].isalnum())
                if hit and kind in ("req", "none"):
                    # A named alternative counts only if the resume includes it.
                    inline = {m for m, r2 in SKILLS if r2.search(s)}
                    alt = set().union(*[(inline & g & have) - {n} for g in ALT_GROUPS if n in g])
                    if EITHER.search(s) and alt:
                        continue            # an alternatives line the resume already satisfies
                    if n in CORE and not YEARS.search(s) and all(SOFT.match(s[m.end():m.end() + 50])
                                                                   for m in rx.finditer(s)):
                        continue            # "C# a plus", "C# experience is beneficial", "GoLang and/or Ruby is a plus"
                    st = bool(STRESS.search(s))
                    if st:
                        stressed.add(n)
                    # a core gap needs a requirement line; a heading-less line counts only when it stresses the
                    # skill (company blurbs, Google's Android intro)
                    if kind == "req" or st:
                        line_of.setdefault(n, s.strip())
    rows, core = [], []
    bank = bank_skills()
    braw = _bullets_only(clean)
    bn = _norm(braw)
    for n, kind in terms.items():
        jd_words = sorted(forms[n], key=str.lower)
        absent = [w for w in jd_words if not _literal(w, tn, w in frag[n])]
        # ok when at least one of the JD's own wordings is in the resume: a matcher that keys on "LLM" is satisfied by
        # "LLMs" even if the JD also spells out "Large Language Models" (the rest stay listed under -v)
        status = "missing" if n not in have else ("wording" if jd_words and len(absent) == len(jd_words) else "ok")
        via = sorted(TRANSFER.get(n, set()) & have) if status == "missing" else []
        if via:
            status = "transfer"
        rk = "pref" if kind == "pref" else "req"
        # on the Skills line only: a JD skill no bullet shows (so tailoring looks for an experience/ bullet)
        sk_only = status in ("ok", "wording") and bn != tn and not any(
            _literal(w, bn, w in frag[n]) for w in (jd_words or [n])) and not rx_of(n).search(braw)   # raw: the lexicon is not
        # written for _norm() text (e.g. fine-?tun, (?-i:Go) need original casing / hyphens)
        rows.append({"skill": n, "kind": rk, "status": status, "jd_words": jd_words, "absent": absent, "via": via,
                     "skills_only": sk_only})
        if rk == "req" and status == "missing" and n in CORE and n in line_of and not (
                n in bank and not re.search(r"coursework|only", bank[n] or "", re.I)):
            core.append({"skill": n, "dip": 2 if n in stressed else 1, "line": line_of.get(n, "")[:120]})
    ryrs = sum(mo for t, mo in roles(clean) if re.search(r"engineer|developer", t, re.I)) / 12
    return {"rows": rows, "hidden": dict(hidden), "jd_years": years, "resume_years": stated_years(ryrs), "core": core}


def core_dip(core):
    """Score dip for a list of core-stack gaps: the largest single dip, at most 2 (never a cap or a skip)."""
    return min(2, max((c["dip"] for c in core), default=0))


def core_text(core):
    """Summarize core-skill gaps and the associated JD evidence for triage."""
    return ", ".join("%s (-%d%s)" % (c["skill"], c["dip"], (': JD "%s"' % c["line"][:90]) if c["line"] else "")
                     for c in core)


_BANK = None


def bank_skills():
    """{lexicon skill: depth note} for skills the experience bank shows (skills.md rows with evidence in
    the 'Where' column; the note says how far it can be claimed, e.g. C++ 'coursework only').
    A JD skill missing from a resume but listed here is true and may go on a tailored copy (modes/tailor.md -> Experience
    bank and tailored resumes)."""
    global _BANK
    if _BANK is None:
        _BANK = {}
        try:
            rows = (_profile.EXPERIENCE / "skills.md").read_text(encoding="utf-8").splitlines()
        except OSError:
            rows = []
        for row in rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            if len(cells) < 2 or not cells[1] or set(cells[0]) <= set("-: ") or cells[0].lower() == "skill":
                continue
            for n, rx in SKILLS:
                if rx.search(cells[0]) and n not in _BANK:
                    _BANK[n] = cells[2] if len(cells) > 2 else ""
    return _BANK


# Optional key in profile/settings.json mapping a write-ups markdown filename inside experience/ to the list of
# Accomplishment numbers authored by the candidate (defaults to empty):
#   "own_writeups": {"writeups.md": [1, 2, 3]}
OWN_WRITEUPS = _profile.setting("own_writeups", {})
# stricter patterns for evidence than for JD matching: a passing mention of "prompt" is insufficient
EVIDENCE_RX = {"prompt engineering": re.compile(r"prompt (engineering|design|templat|tuning|optimi|iteration)", re.I),
               "Node.js": re.compile(r"\bnode\.?js\b", re.I),
               "startup": re.compile(r"\bstartup\b(?! and shutdown| ordering| sequence)", re.I)}  # not app startup
_EVID = None
_BANK_META = {"readme.md", "skills.md", "team-items.md", "claimable-view.md"}
# Bank text that is not evidence of real work: Open questions and Team items sections (a heading and everything under
# it, up to the next heading of the same or a higher level), source / confirmed lines, and inline (source: ...) tags.
_SKIP_SECTION = re.compile(r"^(#{1,6})\s+[*_]*\s*(open questions|team items)\b", re.I)
_HEADING = re.compile(r"^(#{1,6})\s")
_META_LINE = re.compile(r"^\s*(?:[-*]\s+)?[*_]*\s*(sources?|confirmed)\b[*_\s]*:", re.I)
_SOURCE_TAG = re.compile(r"\(\s*sources?:[^)]*\)", re.I)
# The approved wording of a cleared team item: the text after "Approved wording:" up to a blank line or the next
# "Field:" line (a quoted line that wraps stays one wording).
_APPROVED = re.compile(r"(?mis)^[*_]*approved wording[*_]*\s*:[*_]*\s*(.+?)"
                       r"(?=\n\s*\n|\n[*_]*[A-Za-z][\w ]{0,40}[*_]*:\s|\Z)")


def bank_text(text):
    """`text` without what never counts as evidence: Open questions / Team items sections, source and confirmed
    lines, and inline source tags. Headings and every other line are kept."""
    out, skip = [], None
    for line in text.splitlines():
        h = _HEADING.match(line)
        if h and skip is not None and len(h.group(1)) <= skip:
            skip = None
        if skip is None:
            m = _SKIP_SECTION.match(line)
            if m:
                skip = len(m.group(1))
        if skip is not None or _META_LINE.match(line):
            continue
        out.append(_SOURCE_TAG.sub("", line))
    return "\n".join(out)


def approved_wording(item):
    """The approved wording(s) of one team item's text, joined; '' when it has none."""
    return "\n".join(m.group(1).strip() for m in _APPROVED.finditer(item))


def _evidence_chunks():
    """[(label, text)] of experience-bank passages a resume bullet may draw on: candidate-authored write-ups
    configured in settings.json, the approved wording of team items marked cleared in team-items.md (never the rest
    of an item: what teammates did, undecided or declined items), and the role, education and project files without
    their Open questions / Team items sections and source / confirmed lines (bank_text). skills.md is left out: its
    rows are what the Skills line already says."""
    global _EVID
    if _EVID is not None:
        return _EVID
    ex = _profile.EXPERIENCE

    def rd(p):
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    out = []
    writeup_files = set()
    if isinstance(OWN_WRITEUPS, dict):
        for fname, ids in OWN_WRITEUPS.items():
            writeup_files.add(fname.lower())
            keep_ids = {int(x) for x in (ids or [])}
            content = bank_text(rd(os.path.join(ex, fname)))
            for m in re.finditer(r"(?ms)^### Accomplishment (\d+):(.*?)(?=^### |\Z)", content):
                if int(m.group(1)) in keep_ids:
                    out.append(("write-up %s (own)" % m.group(1), m.group(2)))
    ti = rd(os.path.join(ex, "team-items.md"))
    for m in re.finditer(r"(?ms)^## (\d+)\.(.*?)(?=^## |\Z)", ti):
        if re.search(r"(?m)^status: (\*\*)?cleared", m.group(2)):
            wording = approved_wording(m.group(2))
            if wording:
                out.append(("team item %s (cleared)" % m.group(1), wording))
    role_files = [
        os.path.basename(p) for p in sorted(glob.glob(os.path.join(ex, "*.md")))
        if os.path.basename(p).lower() not in _BANK_META and os.path.basename(p).lower() not in writeup_files
    ]
    proj_files = sorted(os.path.relpath(p, ex) for p in glob.glob(os.path.join(ex, "projects", "*.md")))
    for f in role_files + proj_files:
        t = bank_text(rd(os.path.join(ex, f)))
        for para in re.split(r"\n\s*\n", t):
            out.append((f, para))
    _EVID = out
    return out


# Optional skill names never treated as bank evidence.
NO_EVIDENCE = set()
# A tool the sentence says was evaluated / rejected / replaced / moved away from, not used: "evaluated one tool,
# then chose a different one" (the cue comes before the tool in the same sentence).
# A decision word after the cue ("then chose Y") or the "with" of "replaced X with Y" marks the tool that was used.
_NOT_USED = re.compile(r"\b(evaluated|rejected|ruled out|moved away from|migrated away from|moved off|instead of|"
                       r"replac(?:ed|ing)(?! by))\b", re.I)
_USED_AFTER = re.compile(r"\b(then|chose|chosen|picked|selected|adopted|kept|went with|settled on|with)\b", re.I)


def _not_used(text, pos):
    start = max(text.rfind(c, 0, pos) for c in ".;\n!?") + 1
    before = text[start:pos]
    cue = None
    for cue in _NOT_USED.finditer(before):
        pass
    return bool(cue) and not _USED_AFTER.search(before[cue.end():])


def bank_evidence(skill, limit=3):
    """Where the experience bank shows `skill` in work a bullet can describe: [(label, snippet)], own write-ups and
    cleared team items first."""
    if skill in NO_EVIDENCE:
        return []
    rx = EVIDENCE_RX.get(skill) or rx_of(skill)
    hits, seen = [], set()
    for label, text in _evidence_chunks():
        m = next((m for m in rx.finditer(text) if not _not_used(text, m.start())), None)
        if not m or label in seen:
            continue
        seen.add(label)
        a, b = max(0, m.start() - 60), min(len(text), m.end() + 60)
        hits.append((label, re.sub(r"\s+", " ", text[a:b]).strip()))
        if len(hits) >= limit:
            break
    return hits


def bank_has_it(kc):
    """{skill: [(label, snippet)]} for JD skills this resume shows only on its Skills line, or not at all (and not
    under other words), that the bank shows in real work. Each one needs a bullet or a recorded reason (bank_skip:)."""
    out = {}
    for r in kc["rows"]:
        if r.get("skills_only") or r["status"] == "missing":
            ev = bank_evidence(r["skill"])
            if ev:
                out[r["skill"]] = ev
    return out


def keyword_line(kc):
    """One-line summary for the job file's keyword_check: field (and NEEDS-YOU readers)."""
    req = [r for r in kc["rows"] if r["kind"] == "req"]
    pref = [r for r in kc["rows"] if r["kind"] == "pref"]
    lit = lambda rs: sum(r["status"] == "ok" for r in rs)
    sem = lambda rs: sum(r["status"] != "missing" for r in rs)
    parts = [f"required literal {lit(req)}/{len(req)} (by meaning {sem(req)}/{len(req)})",
             f"preferred literal {lit(pref)}/{len(pref)}"]
    bank = bank_skills()
    miss = [r["skill"] for r in req if r["status"] == "missing" and r["skill"] not in bank]
    banked = [r["skill"] for r in req if r["status"] == "missing" and r["skill"] in bank]
    word = [f"{'/'.join(r['absent'][:2])} ({r['skill']} under other words)" for r in req if r["status"] == "wording"]
    if miss:
        parts.append("missing: " + ", ".join(miss))
    if banked:
        parts.append("in experience bank, not on this resume: " + ", ".join(
            f"{b} ({bank[b][:50]})" if bank[b] else b for b in banked) + " (skills.md; a tailored copy may add it)")
    if word:
        parts.append("JD wording not in resume: " + ", ".join(word))
    sk = [f"{r['skill']}{' (pref)' if r['kind'] == 'pref' else ''}" for r in kc["rows"] if r.get("skills_only")]
    if sk:
        parts.append("Skills line only, no bullet shows it: " + ", ".join(sk) +
                     " (tailoring: look for an experience/ bullet that shows it)")
    trans = [f"{r['skill']} (from {'/'.join(r['via'])})" for r in req if r["status"] == "transfer"]
    if trans:
        parts.append("transferable, JD word not on resume: " + ", ".join(trans))
    bh = bank_has_it(kc)
    if bh:
        parts.append("BANK HAS IT (add a bullet or record bank_skip:): " + ", ".join(
            "%s -> %s" % (s, ev[0][0]) for s, ev in sorted(bh.items())))
    if kc.get("core"):
        parts.append("CORE GAP, likely knockout (heads-up, score -%d): %s" % (core_dip(kc["core"]), core_text(kc["core"])))
    if kc["hidden"]:
        parts.append("hidden characters in PDF text: " + ", ".join(f"{k} x{v}" for k, v in kc["hidden"].items()))
    if kc["jd_years"] and kc["jd_years"] > kc["resume_years"] + 0.5:
        parts.append(f"JD asks {kc['jd_years']}+ yrs, resume shows {kc['resume_years']}")
    return "; ".join(parts)


def coverage(kc):
    """(literal_ok, by_meaning, total) over the JD's required skills: the numbers triage, the resume pick and the
    pre-upload check use."""
    req = [r for r in kc["rows"] if r["kind"] == "req"]
    return sum(r["status"] == "ok" for r in req), sum(r["status"] != "missing" for r in req), len(req)


_TRACK_TEXT = {}


def track_texts(tracks=None):
    """Extracted text of each track's current PDF (cached per process)."""
    tracks = _profile.tracks() if tracks is None else tracks
    for t in tracks:
        if t not in _TRACK_TEXT:
            pdf = ra.current(t)
            _TRACK_TEXT[t] = resume_text(pdf) if pdf else ""
    return {t: _TRACK_TEXT[t] for t in tracks if _TRACK_TEXT.get(t)}


def keyword_summary(jd, tracks=None):
    """One line for a triage row: literal / by-meaning required coverage per track resume, the required skills no
    resume shows, and those present only under other words. Empty when the JD names no lexicon skill."""
    per, missing, wording, core = [], None, set(), None
    for t, txt in track_texts(tracks).items():
        kc = keyword_check(jd, txt)
        lit, sem, tot = coverage(kc)
        if not tot:
            return ""
        per.append(f"{t} literal {lit}/{tot}, by meaning {sem}/{tot}")
        miss = {r["skill"] for r in kc["rows"] if r["kind"] == "req" and r["status"] == "missing"}
        missing = miss if missing is None else missing & miss
        wording |= {r["skill"] for r in kc["rows"] if r["kind"] in ("req",) and r["status"] in ("wording", "transfer")}
        here = {c["skill"]: c for c in kc.get("core", [])}
        core = here if core is None else {k: v for k, v in core.items() if k in here}
    line = " | ".join(per)
    if missing:
        bank = bank_skills()
        line += " ; missing on every resume: " + ", ".join(sorted(missing))
        if missing & set(bank):
            line += " (in experience bank: " + ", ".join(sorted(missing & set(bank))) + ")"
    if wording:
        line += " ; only under other words: " + ", ".join(sorted(wording))
    if core:
        cs = list(core.values())
        line += " ; CORE GAP (heads-up, dip the score by %d, no cap): %s" % (core_dip(cs), core_text(cs))
    return line


def pdftotext():
    exe = shutil.which("pdftotext")
    # Git for Windows ships it in mingw64/bin (older installs) or ucrt64/bin
    for c in [exe, r"C:\Program Files\Git\ucrt64\bin\pdftotext.exe", r"C:\Program Files\Git\mingw64\bin\pdftotext.exe"]:
        if c and os.path.exists(c):
            return c
    sys.exit("pdftotext not found (Git for Windows ships it in ucrt64/bin or mingw64/bin)")


def resume_text(path, layout=False):
    path = str(_profile.require(path))
    if path.lower().endswith(".pdf"):
        args = [pdftotext()] + (["-layout"] if layout else []) + ["-enc", "UTF-8", path, "-"]
        return subprocess.run(args, capture_output=True, check=True).stdout.decode("utf-8", "replace")
    return open(path, encoding="utf-8").read()


def resume_skills(text):
    return {n for n, rx in SKILLS if rx.search(text)}


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
RANGE = re.compile(r"\b([A-Z][a-z]{2})\w*\.? (\d{4})\s*[-–]\s*(Present|Current|Now|([A-Z][a-z]{2})\w*\.? (\d{4}))", re.I)


def roles(text, today=None):
    if today is None:
        now = datetime.date.today()
        today = (now.year, now.month)
    out, prev = [], ""
    for line in text.splitlines():
        # Degree dates do not count toward work experience.
        if re.match(r"\s*EDUCATION\b", line, re.I):
            break
        m = RANGE.search(line)
        if not m or m.group(1).lower()[:3] not in MONTHS:
            prev = line.strip() or prev
            continue
        # raw extraction puts a right-aligned date on its own line, under the title
        line = (line[:m.start()].strip() or prev) + " " + line[m.start():]
        m = RANGE.search(line)
        a = int(m.group(2)) * 12 + MONTHS.index(m.group(1).lower()[:3])
        if m.group(4):
            b = int(m.group(5)) * 12 + MONTHS.index(m.group(4).lower()[:3])
        else:
            b = today[0] * 12 + today[1] - 1
        out.append((line[:m.start()].strip(), b - a + 1))
    return out


def cmd_pools(a):
    rows = load_pool(since=a.since, include_unapplied=a.all)
    c = collections.Counter((j["track"], j.get("status") or "", j.get("resume") or "") for j in rows)
    print(f"{'track':5} {'status':13} {'resume':6} n")
    for k in sorted(c):
        print(f"{k[0]:5} {k[1]:13} {k[2] or '-':6} {c[k]}")


def cmd_parse(a):
    raw, lay = resume_text(a.resume), resume_text(a.resume, layout=True)
    print("pages:", raw.count("\f") or 1)
    bad = sorted({ch for ch in raw if ord(ch) > 126 and ch not in "–—’‘“”•·&"} | ({"\ufffd"} & set(raw)))
    print("odd characters:", " ".join(f"U+{ord(ch):04X}" for ch in bad) or "none")
    for name, rx in [("email", r"[\w.+-]+@[\w-]+\.[\w.]+"), ("phone", r"\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}"),
                     ("linkedin", r"linkedin\.com/in/[\w-]+"), ("github", r"github\.com/[\w-]+")]:
        m = re.search(rx, raw)
        print(f"{name:9}", m.group(0) if m else "MISSING")
    heads = [l.strip() for l in raw.splitlines() if l.strip().isupper() and 3 < len(l.strip()) < 40]
    print("sections:", " | ".join(heads))
    for t in ("EXPERIENCE", "EDUCATION", "SKILL"):
        if not any(t in h for h in heads):
            print(f"  MISSING section header containing {t}")
    print("roles (title line -> months):")
    total = 0
    for t, mo in roles(raw):
        total += mo
        print(f"  {mo:3} mo  {t[:90]}")
    eng = sum(mo for t, mo in roles(raw) if re.search(r"engineer|developer", t, re.I))
    extra = f" (date sum; settings stated_years={STATED_YEARS})" if STATED_YEARS is not None else ""
    print(f"  engineering titles: {eng / 12:.1f} yrs; all roles: {total / 12:.1f} yrs{extra}")
    # each school line should carry its own date in reading order, or a parser cannot attach it
    edu = raw.split("EDUCATION", 1)[1] if "EDUCATION" in raw else ""
    lines = [l.strip() for l in edu.splitlines() if l.strip()]
    print("education, in extraction order:")
    for l in lines[:12]:
        print("  ", l)
    school = [l for l in lines if re.search(r"universit|college|institute", l, re.I)]
    dated = [l for l in school if re.search(r"\b(19|20)\d{2}\b", l)]
    if school and len(dated) < len(school):
        print(f"  WARNING: {len(school) - len(dated)} of {len(school)} school lines have no date on the same line; "
              "dates/locations come out detached, so the ATS may not attach them")
    lay_edu = lay.split("EDUCATION", 1)[1] if "EDUCATION" in lay else ""
    print("education, layout mode (right column alignment):")
    for l in [x for x in lay_edu.splitlines() if x.strip()][:8]:
        print("  ", re.sub(r"\s{3,}", "  ||  ", l.strip()))


def cmd_cover(a):
    text = resume_text(a.resume)
    have = resume_skills(text)
    yrs = stated_years(sum(mo for t, mo in roles(text) if re.search(r"engineer|developer", t, re.I)) / 12)
    pool = load_pool(a.track, a.since, a.all)
    by = collections.defaultdict(list)
    for j in pool:
        by[j["track"]].append(j)
    print(f"resume: {os.path.basename(a.resume)}  ({len(have)} lexicon skills, {yrs:.1f} yrs engineering)")
    for tr in sorted(by):
        js = by[tr]
        miss_req, miss_pref, covs, over = collections.Counter(), collections.Counter(), [], 0
        per = []
        for j in js:
            terms, y = jd_terms(j["jd"], have)
            req = [n for n, k in terms.items() if k in ("req", "none")]
            cov = sum(n in have for n in req) / len(req) if req else 1.0
            covs.append(cov)
            for n, k in terms.items():
                if n not in have:
                    (miss_req if k in ("req", "none") else miss_pref)[n] += 1
            if y and y > yrs + 0.5:
                over += 1
            per.append((cov, j, y, [n for n in req if n not in have]))
        rej = [c for c, j, _, _ in per if j.get("status") == "rejected"]
        sub = [c for c, j, _, _ in per if j.get("status") != "rejected"]
        print(f"\n== {tr}: {len(js)} JDs  median required-coverage {statistics.median(covs):.0%}"
              f"  (rejected {statistics.median(rej):.0%} n={len(rej)}" if rej else f"\n== {tr}: {len(js)} JDs  median "
              f"required-coverage {statistics.median(covs):.0%}  (rejected n=0", end="")
        print(f", others {statistics.median(sub):.0%} n={len(sub)})" if sub else ")")
        print(f"   asks more years than the resume shows ({yrs:.1f}): {over} of {len(js)}")
        print("   missing, required/unsectioned:", ", ".join(f"{n} {c}" for n, c in miss_req.most_common(12)))
        print("   missing, preferred only:      ", ", ".join(f"{n} {c}" for n, c in miss_pref.most_common(8)))
        if a.verbose:
            for cov, j, y, m in sorted(per, key=lambda x: x[0]):
                print(f"   {cov:4.0%} {j.get('status', '')[:4]} {y or '-':>2}y  {j['company'][:22]:22} {j['title'][:44]:44} -{','.join(m[:5])}")


def write_blind_jd(out, jid, j):
    jd = re.sub(r"\n{3,}", "\n\n", j["jd"])
    # drop benefits / EEO tails, which only cost tokens
    keep = [s for kind, s in sections(jd) if kind != "other"]
    body = "\n".join(keep)
    if len(body) < 0.4 * len(jd):  # a header misread as boilerplate; keep the whole JD
        body = jd
    body = body[:7000]
    # one-line header fields, the JD in an untrusted fence, the reminder after it outside the fence (#9)
    one = prompt_fence.sanitize_line
    open(os.path.join(out, "jds", jid + ".md"), "w", encoding="utf-8").write(
        f"# {jid}\nCompany: {one(j.get('company'))}\nTitle: {one(j.get('title'))}\n"
        f"Location: {one(j.get('location') or 'n/a')}\n\n"
        f"{prompt_fence.fence(body, 'POSTING', keys=('Company:', 'Title:', 'Location:'), headings=True)}\n\n"
        f"{prompt_fence.reminder()}\n")


OVERRIDE_GAP = 2
KEYWORD_TIP_FIT, KEYWORD_TIP = 1, 2   # a 1-point fit lead plus 2+ more required JD keywords word for word switches
KEYWORD_LOW = 0.6                     # under 60% of required JD skills word for word: keyword_check starts with LOW


def cmd_pick(a):
    rng = random.Random(a.seed)
    os.makedirs(os.path.join(a.out, "jds"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "results"), exist_ok=True)
    if a.files:
        jobs = [read_job(jobfiles.find(f)) for f in a.files]
    else:
        unsent = {"found", "ready_to_fill", "ready_for_review"}
        jobs = [read_job(p) for p in jobfiles.paths(closed=False)]
        jobs = [j for j in jobs if j.get("status") in unsent and (not a.track or j["track"] in a.track)]
    use = dict(u.split("=", 1) for u in (a.use or []))
    tracks = [t for t in _profile.tracks() if t in use or ra.current(t)]
    labels = {_profile.blind_label(i): t for i, t in enumerate(rng.sample(tracks, len(tracks)))}
    for tr, f in use.items():
        _need_pdf(f, f"--use {tr}=")
        if tr not in tracks:
            sys.exit(f"Unknown track in --use: {tr}")
    if not labels:
        sys.exit(f"No resume PDFs in {_profile.RESUMES}. Check CENTOIST_PROFILE.")
    key = {"labels": {}, "jobs": {}}
    for lab, tr in labels.items():
        src = os.path.abspath(use[tr]) if tr in use else ra.current(tr)
        rec = ra.snap(src)
        open(os.path.join(a.out, f"resume-{lab}.txt"), "w", encoding="utf-8").write(resume_text(src))
        key["labels"][lab] = {"track": tr, "sha": rec["sha"], "file": rec["file"]}
    n = 0
    for j in sorted(jobs, key=lambda j: j["file"]):
        if len(j["jd"]) < 300:
            print("skipped (no JD):", j["file"])
            continue
        n += 1
        jid = f"J{n:02d}"
        write_blind_jd(a.out, jid, j)
        key["jobs"][jid] = {"file": j["file"], "resume": j.get("resume"), "track": j["track"], "status": j.get("status")}
    json.dump(key, open(os.path.join(a.out, "key.json"), "w", encoding="utf-8"), indent=1)
    print(f"{n} JDs and resumes {', '.join(sorted(labels))} in {a.out} "
          f"(key.json maps labels and files; do not give it to the screener)")


def cmd_pick_apply(a):
    key = json.load(open(os.path.join(a.out, "key.json"), encoding="utf-8"))
    lab2tr = {lab: v["track"] for lab, v in key["labels"].items()}
    rf = os.path.join(a.out, "results", "pick.json")
    if not os.path.exists(rf):
        # accept a single results/*.json file when pick.json is not present
        found = glob.glob(os.path.join(a.out, "results", "*.json"))
        if len(found) != 1:
            sys.exit(f"no results/pick.json in {a.out} ({len(found)} other .json files)")
        rf = found[0]
        print("reading", os.path.basename(rf))
    res = json.load(open(rf, encoding="utf-8"))
    for r in sorted(res, key=lambda r: r["id"]):
        k = key["jobs"].get(r["id"])
        if not k:
            print("unknown id", r["id"])
            continue
        fit = {lab2tr[l]: v for l, v in r["fit"].items()}
        ko = {lab2tr[l] for l, v in (r.get("knockouts") or {}).items() if v}
        default = k.get("track") or _profile.field_track(k.get("resume"))
        # literal keyword coverage of each slot's exact PDF against this JD.
        # It tips a 1-point fit lead, never a tie or a 2+ point gap.
        jd = read_job(jobfiles.find(k["file"]))["jd"]
        cov = {}
        for v in key["labels"].values():
            kc = keyword_check(jd, resume_text(os.path.join(_profile.PROFILE, v["file"])))
            cov[v["track"]] = coverage(kc)
        lit = lambda t: cov.get(t, (0, 0, 0))[0]
        best = max(fit, key=lambda t: (fit[t], t == default, lit(t)))
        gap = fit[best] - fit.get(default, 0)
        if default not in fit or (best != default and (gap >= OVERRIDE_GAP or (default in ko and best not in ko))):
            pick, why = best, f"switched to {best}"
        elif best != default and gap >= KEYWORD_TIP_FIT and lit(best) - lit(default) >= KEYWORD_TIP:
            pick, why = best, f"switched to {best} (fit +{gap} and {lit(best) - lit(default)} more required JD keywords)"
        else:
            pick, why = default, f"kept {default} (default)"
        line = " / ".join(f"{t} {fit[t]}" for t in sorted(fit, key=lambda t: -fit[t]))
        kwl = " / ".join(f"{t} {cov[t][0]}/{cov[t][2]}" for t in sorted(cov, key=lambda t: -cov[t][0]) if cov[t][2])
        check = f"{line}; keywords {kwl}; {why}" + (f"; {r['why'][:140]}" if r.get("why") else "")
        print(f"{r['id']} {k['file'][:58]:58} {k['resume'] or '-':5} -> {pick:5} | {line} | keywords {kwl}")
        if a.write:
            fields = {"resume": pick, "resume_check": check}
            # literal keyword coverage of the chosen PDF (the exact file the screener saw for that slot)
            src = next((v for v in key["labels"].values() if v["track"] == pick), None)
            jf = jobfiles.find(k["file"])
            if src:
                kpdf = os.path.join(_profile.PROFILE, src["file"])
                kc = keyword_check(read_job(jf)["jd"], resume_text(kpdf))
                l2, _, tot = coverage(kc)
                low = tot and l2 / tot < KEYWORD_LOW
                fields["keyword_check"] = ("LOW " if low else "") + keyword_line(kc)
                print("   keywords:", fields["keyword_check"][:200])
            jobfiles.set_fields(jf, fields, after="resume")
            if src:
                # the PDF this keyword_check came from (gate.py compares it with the resume being sent)
                jobfiles.set_fields(jf, {"keyword_check_sha": ra.sha12(kpdf)}, after="keyword_check")


def job_resume_pdf(resume_field):
    """Current PDF named by a job's resume field, or None."""
    return ra.current(_profile.field_track(resume_field))


def _need_pdf(path, what):
    """Refuse a resume that is not a PDF (a .md hides '# **SKILLS**' from _bullets_only and keeps Docs escapes)."""
    if path and not path.lower().endswith(".pdf"):
        sys.exit(f"{what} {path} is not a PDF: render the PDF first (resume_pdf.py MD --out PDF), then pass the PDF")


def cmd_kw(a):
    if a.resume:
        _need_pdf(ra.resolve(a.resume), "--resume")
    for f in a.files:
        path = jobfiles.find(f)
        j = read_job(path)
        pdf = ra.resolve(a.resume) if a.resume else job_resume_pdf(_profile.job_track(j))
        if not pdf or not os.path.exists(pdf):
            print(f"{j['file']}: no resume PDF for {j.get('resume')!r} in {_profile.RESUMES}. Check CENTOIST_PROFILE.")
            continue
        if len(j["jd"]) < 300:
            print(f"{j['file']}: no JD saved")
            continue
        kc = keyword_check(j["jd"], resume_text(pdf))
        line = keyword_line(kc)
        print(f"== {j['file']}  [{_profile.rel(pdf)}]\n   {line}")
        if a.verbose:
            for r in sorted(kc["rows"], key=lambda r: (r["kind"], r["status"] == "ok", r["skill"])):
                print(f"   {r['kind']:4} {('skills' if r.get('skills_only') else r['status']):7} {r['skill']:24} JD says: {', '.join(r['jd_words'])[:60]}"
                      + (f"  | not in resume: {', '.join(r['absent'])[:50]}" if r['absent'] and r['status'] != 'missing' else ""))
            for s, ev in sorted(bank_has_it(kc).items()):
                for label, snip in ev:
                    print(f"   BANK {s:20} {label}: ...{snip[:110]}...")
        if a.write:
            jobfiles.set_fields(path, {"keyword_check": line}, after="resume_check" if "resume_check" in open(
                path, encoding="utf-8").read().split("\n---\n", 1)[0] else "resume")
            # the PDF this line came from (gate.py fails when it is not the resume being sent)
            jobfiles.set_fields(path, {"keyword_check_sha": ra.sha12(pdf)}, after="keyword_check")


def _pdf_arg(x):
    """A track name, a PDF path, or git:REV:profile/relative/path.pdf (an earlier committed version, e.g.
    git:HEAD~1:resumes/<track>/resume.pdf) -> a readable PDF path."""
    if x.startswith("git:"):
        rev, rel = jobfiles.git_spec(x)
        data = subprocess.run(["git", "-C", _profile.PROFILE, "show", "%s:./%s" % (rev, rel)], capture_output=True, check=True).stdout
        fd, out = tempfile.mkstemp(suffix=".pdf"); os.close(fd)
        open(out, "wb").write(data)
        return out
    return str(_profile.require(ra.resolve(x) or _profile.resume_path(x)))


def cmd_kwdiff(a):
    """Keyword coverage of the queued roles under an old vs a new version of one track resume. Run it after any word
    trim on a base resume, before installing it, to make sure required keywords aren't accidentally dropped."""
    old_t, new_t = resume_text(_pdf_arg(a.old)), resume_text(_pdf_arg(a.new))
    sts = set(a.status.split(","))
    n, same, rows, lost_all = 0, 0, [], collections.Counter()
    for p in jobfiles.paths(closed=False):
        fm = jobfiles.read(p)
        if fm.get("status") not in sts or _profile.job_track(fm) != a.track:
            continue
        j = read_job(p)
        if len(j["jd"]) < 300:
            continue
        o, w = keyword_check(j["jd"], old_t), keyword_check(j["jd"], new_t)
        have = lambda kc, ok: {r["skill"] for r in kc["rows"] if (r["status"] == "ok" if ok else r["status"] != "missing")}
        lost, lostlit = sorted(have(o, False) - have(w, False)), sorted(have(o, True) - have(w, True))
        gained = sorted(have(w, True) - have(o, True))
        n += 1
        if coverage(o) == coverage(w) and not lost and not lostlit:
            same += 1
            continue
        lost_all.update(lost + [s for s in lostlit if s not in lost])
        rows.append((os.path.basename(p), fm.get("score"), coverage(o), coverage(w), lost, lostlit, gained))
    print(f"{a.track}: {n} queued roles checked, {same} unchanged, {len(rows)} changed")
    if lost_all:
        print("lost most often:", ", ".join(f"{k} x{v}" for k, v in lost_all.most_common(8)))
    for f, sc, co, cw, lost, lostlit, gained in rows[: a.limit]:
        print(f"  {sc} {f[:70]:70} lit {co[0]}/{co[2]} -> {cw[0]}/{cw[2]}  lost {lost or lostlit}  gained {gained}")
    if rows and len(rows) > a.limit:
        print(f"  ... {len(rows) - a.limit} more (--limit)")


def cmd_sample(a):
    rng = random.Random(a.seed)
    os.makedirs(os.path.join(a.out, "jds"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "results"), exist_ok=True)
    pool = load_pool(a.track, a.since)
    key = {}
    for tr in sorted({j["track"] for j in pool}):
        js = [j for j in pool if j["track"] == tr]
        rej = [j for j in js if j.get("status") == "rejected"]
        rest = [j for j in js if j.get("status") != "rejected"]
        rng.shuffle(rej); rng.shuffle(rest)
        k = min(len(rej), a.n // 2)
        pick = rej[:k] + rest[:a.n - k]
        rng.shuffle(pick)
        for i, j in enumerate(pick, 1):
            jid = f"{tr}-{i:02d}"
            write_blind_jd(a.out, jid, j)
            key[jid] = {"file": j["file"], "status": j["status"], "resume_used": j.get("resume"),
                        "score": j["score"], "found": (j.get("found") or "")[:10]}
    json.dump(key, open(os.path.join(a.out, "key.json"), "w", encoding="utf-8"), indent=1)
    print(f"{len(key)} JDs in {a.out}/jds (key.json holds outcomes; do not give it to the screener)")


def cmd_report(a):
    key = json.load(open(os.path.join(a.out, "key.json"), encoding="utf-8"))
    for rf in sorted(glob.glob(os.path.join(a.out, "results", "*.json"))):
        res = json.load(open(rf, encoding="utf-8"))
        label = os.path.splitext(os.path.basename(rf))[0]
        print(f"\n######## {label}: {len(res)} screens")
        by = collections.defaultdict(list)
        for r in res:
            by[r["id"].rsplit("-", 1)[0]].append(r)
        for tr in sorted(by):
            rs = by[tr]
            adv = collections.Counter(r["advance"] for r in rs)
            fits = [r["fit"] for r in rs]
            print(f"\n== {tr}: n={len(rs)}  advance yes {adv['yes']} / maybe {adv['maybe']} / no {adv['no']}"
                  f"  median fit {statistics.median(fits)}")
            for st in ("rejected", "other"):
                g = [r for r in rs if (key.get(r["id"], {}).get("status") == "rejected") == (st == "rejected")]
                if g:
                    print(f"   {st:8} n={len(g)}  advance-yes {sum(r['advance'] == 'yes' for r in g)}"
                          f"  median fit {statistics.median([r['fit'] for r in g])}")
            miss = collections.Counter(m.lower() for r in rs for m in r.get("missing_required", []))
            print("   recurring missing requirements:", "; ".join(f"{m} ({c})" for m, c in miss.most_common(8)))
            ko = collections.Counter(k.lower() for r in rs for k in r.get("knockouts", []))
            if ko:
                print("   knockouts:", "; ".join(f"{m} ({c})" for m, c in ko.most_common(6)))
            cred = collections.Counter(c.lower() for r in rs for c in r.get("credited", []))
            print("   bullets that carried it:", "; ".join(f"{m} ({c})" for m, c in cred.most_common(6)))
            buried = [r["buried"] for r in rs if r.get("buried")]
            if buried:
                print("   buried strengths:", " | ".join(buried[:4]))
            for r in sorted(rs, key=lambda r: r["fit"]):
                k = key.get(r["id"], {})
                print(f"   {r['fit']:>2} {r['advance']:5} {k.get('status', '?')[:4]:4} {r['id']} {r.get('one_line', '')[:110]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("pools"); p.add_argument("--since"); p.add_argument("--all", action="store_true")
    p = sp.add_parser("parse"); p.add_argument("resume")
    p = sp.add_parser("cover"); p.add_argument("resume"); p.add_argument("--track", nargs="*")
    p.add_argument("--since"); p.add_argument("--all", action="store_true"); p.add_argument("-v", "--verbose", action="store_true")
    p = sp.add_parser("sample"); p.add_argument("out"); p.add_argument("--n", type=int, default=10)
    p.add_argument("--track", nargs="*"); p.add_argument("--since"); p.add_argument("--seed", type=int, default=1)
    p = sp.add_parser("report"); p.add_argument("out")
    p = sp.add_parser("pick"); p.add_argument("out"); p.add_argument("files", nargs="*")
    p.add_argument("--track", nargs="*"); p.add_argument("--seed", type=int, default=1)
    p.add_argument("--use", nargs="*", metavar="TRACK=PDF", help="use this PDF for TRACK instead of its current one")
    p = sp.add_parser("pick-apply"); p.add_argument("out"); p.add_argument("--write", action="store_true")
    p = sp.add_parser("kw"); p.add_argument("files", nargs="+")
    p.add_argument("--resume", dest="kw_resume", help="track name or PDF (default: the job's resume: field)")
    p.add_argument("--write", action="store_true"); p.add_argument("-v", "--verbose", action="store_true")
    p = sp.add_parser("kwdiff", help="queued roles' keyword coverage: old vs new version of a track resume")
    p.add_argument("old", help="PDF, track, or git:REV:profile-relative-path.pdf")
    p.add_argument("new", help="PDF or track (default use: the new draft before installing it)")
    p.add_argument("--track", required=True, help="resume track selected in the job files")
    p.add_argument("--status", default="ready_to_fill,ready_for_review")
    p.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()
    if a.cmd == "kwdiff":
        return cmd_kwdiff(a)
    if a.cmd == "kw":
        a.resume = a.kw_resume
        return cmd_kw(a)
    if getattr(a, "resume", None):
        requested = a.resume
        a.resume = ra.resolve(requested)
        _profile.require(a.resume or _profile.resume_path(requested))
        print(f"version {ra.snap(a.resume)['sha']}  {_profile.rel(a.resume)}")
    {"pools": cmd_pools, "parse": cmd_parse, "cover": cmd_cover, "sample": cmd_sample, "report": cmd_report,
     "pick": cmd_pick, "pick-apply": cmd_pick_apply}[a.cmd](a)


if __name__ == "__main__":
    main()
