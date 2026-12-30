"""Triage result files (scored.py / scored.json) read as data, never run (Centoist #4).

Triage subagents read raw postings and then write these files, so a posting that steers a subagent could put code
in them. The parent therefore never exec()s or imports them; this module parses them instead:

- .json: a JSON list of objects.
- .py: parsed with ast, nothing executed. Allowed: an optional docstring, then top-level `NAME = [row, ...]`
  assignments (each name once). A row is `dict(key=value, ...)` or `{"key": value, ...}`; a value is a str, int,
  float, bool or None literal, a +/- sign on a number, or a list / tuple / dict of those. Anything else (a call,
  a name, an attribute, an f-string, an operator, an import, a statement) is refused.

Rows then pass check_rows(): string keys, the row key present and well-formed (J rows: id, the LinkedIn id as text;
B rows: i, an int), score a number from 0 to 10, text fields text. A refusal raises ScoredFileError and the callers
exit 2 without writing anything.

dump() writes rows back in the same data-only form ("VAR = [...]" via repr of plain literals, byte-identical to the
old merge output) or as JSON, so merged files are loaded with load() too.

    import scored_io
    rows = scored_io.load("WORK/scored.py", "J")
"""
import ast
import json
import keyword
import math
import os
import re

MAX_BYTES = 20 * 1024 * 1024   # a triage file is a few KB; refuse anything absurd before parsing it
MAX_DEPTH = 8                  # nesting of lists / dicts inside one value
KEY_FIELD = {"J": "id", "B": "i"}
TEXT_FIELDS = ("company", "title", "ats", "resume", "why", "gaps")
_ROW_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ScoredFileError(ValueError):
    """A scored file that is not plain data, or whose rows fail the schema."""


def _where(path, node):
    line = getattr(node, "lineno", None)
    return "%s:%d" % (path, line) if line else str(path)


def _literal(path, node, depth=0):
    """The value of a literal node, refusing everything that is not plain data."""
    if depth > MAX_DEPTH:
        raise ScoredFileError("%s: value nested too deeply" % _where(path, node))
    if isinstance(node, ast.Constant):
        if type(node.value) in (str, int, float, bool, type(None)):
            if type(node.value) is float and not math.isfinite(node.value):
                raise ScoredFileError("%s: non-finite number" % _where(path, node))
            return node.value
        raise ScoredFileError("%s: %s literal not allowed" % (_where(path, node), type(node.value).__name__))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)) \
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float):
        v = node.operand.value
        if type(v) is float and not math.isfinite(v):   # -1e999 is -inf
            raise ScoredFileError("%s: non-finite number" % _where(path, node))
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_literal(path, e, depth + 1) for e in node.elts]
    if isinstance(node, ast.Dict):
        out = {}
        for k, v in zip(node.keys, node.values):
            if k is None:
                raise ScoredFileError("%s: ** unpacking not allowed" % _where(path, node))
            key = _literal(path, k, depth + 1)
            if not isinstance(key, (str, int, float, bool, type(None))):
                raise ScoredFileError("%s: dict key must be a plain literal" % _where(path, k))
            out[key] = _literal(path, v, depth + 1)
        return out
    raise ScoredFileError("%s: %s not allowed (data only: literals, lists, dicts)" % (_where(path, node),
                                                                                   type(node).__name__))


def _row(path, node):
    if isinstance(node, ast.Call):
        if not (isinstance(node.func, ast.Name) and node.func.id == "dict") or node.args:
            raise ScoredFileError("%s: a row is dict(key=value, ...) or {...}; other calls are not allowed"
                                  % _where(path, node))
        row = {}
        for kw in node.keywords:
            if kw.arg is None:
                raise ScoredFileError("%s: ** unpacking not allowed" % _where(path, kw))
            if kw.arg in row:   # Python itself refuses a repeated keyword
                raise ScoredFileError("%s: %s given twice" % (_where(path, kw), kw.arg))
            row[kw.arg] = _literal(path, kw.value, 1)
        return row
    if isinstance(node, ast.Dict):
        row = {}
        for k, v in zip(node.keys, node.values):
            if not (isinstance(k, ast.Constant) and type(k.value) is str):
                raise ScoredFileError("%s: row keys must be string literals" % _where(path, k or node))
            row[k.value] = _literal(path, v, 1)
        return row
    raise ScoredFileError("%s: a row is dict(key=value, ...) or {...}, not %s" % (_where(path, node),
                                                                                  type(node).__name__))


def _read(path):
    p = os.fspath(path)
    if os.path.getsize(p) > MAX_BYTES:
        raise ScoredFileError("%s: larger than %d bytes" % (p, MAX_BYTES))
    try:
        with open(p, encoding="utf-8-sig") as f:
            return p, f.read()
    except UnicodeDecodeError as e:
        raise ScoredFileError("%s: not UTF-8 (%s)" % (p, e)) from e


def parse_py(path):
    """{NAME: [row, ...]} from a .py scored file, parsed with ast and never executed."""
    p, src = _read(path)
    try:
        tree = ast.parse(src, filename=p, mode="exec")
    except SyntaxError as e:
        raise ScoredFileError("%s:%s: syntax error: %s" % (p, e.lineno or 0, e.msg)) from e
    except (ValueError, RecursionError, MemoryError) as e:
        raise ScoredFileError("%s: cannot parse (%s)" % (p, type(e).__name__)) from e
    found = {}
    for n, stmt in enumerate(tree.body):
        if n == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) \
                and type(stmt.value.value) is str:
            continue   # module docstring
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)):
            raise ScoredFileError("%s: only `NAME = [rows]` assignments are allowed, not %s"
                                  % (_where(p, stmt), type(stmt).__name__))
        name = stmt.targets[0].id
        if name in found:
            raise ScoredFileError("%s: %s assigned twice" % (_where(p, stmt), name))
        if not isinstance(stmt.value, (ast.List, ast.Tuple)):
            raise ScoredFileError("%s: %s must be a list of rows" % (_where(p, stmt), name))
        try:
            found[name] = [_row(p, e) for e in stmt.value.elts]
        except RecursionError as e:
            raise ScoredFileError("%s: nested too deeply" % _where(p, stmt)) from e
    return found


def _no_constant(name):
    raise ValueError("non-finite number %s" % name)


def parse_json(path):
    p, src = _read(path)
    try:
        data = json.loads(src, parse_constant=_no_constant)
    except (ValueError, RecursionError) as e:
        raise ScoredFileError("%s: not valid JSON (%s)" % (p, e)) from e
    if not isinstance(data, list):
        raise ScoredFileError("%s: JSON must be a list of objects, not %s" % (p, type(data).__name__))
    return data


def check_rows(rows, var, where="rows"):
    """Schema check of loaded rows; raises ScoredFileError naming the first bad row."""
    if not isinstance(rows, list):
        raise ScoredFileError("%s: not a list of rows" % where)
    key = KEY_FIELD.get(var)
    for n, r in enumerate(rows):
        at = "%s: row %d" % (where, n)
        if not isinstance(r, dict):
            raise ScoredFileError("%s is %s, not a dict" % (at, type(r).__name__))
        for k in r:
            if not (isinstance(k, str) and _ROW_KEY.fullmatch(k)):
                raise ScoredFileError("%s: bad key %r" % (at, k))
        if key == "id":
            v = r.get("id")
            if not ((type(v) is str and _JOB_ID.fullmatch(v)) or (type(v) is int and v >= 0)):
                raise ScoredFileError("%s: id must be the job id ([A-Za-z0-9_-]), got %r" % (at, v))
        elif key == "i":
            v = r.get("i")
            if not (type(v) is int and v >= 0):
                raise ScoredFileError("%s: i must be a non-negative int, got %r" % (at, v))
        if "score" in r:
            s = r["score"]
            if type(s) not in (int, float) or not math.isfinite(s) or not 0 <= s <= 10:
                raise ScoredFileError("%s: score must be a number from 0 to 10, got %r" % (at, s))
        for f in TEXT_FIELDS:
            if f in r and r[f] is not None and not isinstance(r[f], str):
                raise ScoredFileError("%s: %s must be text, got %s" % (at, f, type(r[f]).__name__))
        loc = r.get("location")
        if loc is not None and not isinstance(loc, str) and not (
                isinstance(loc, list) and all(isinstance(x, str) for x in loc)):
            raise ScoredFileError("%s: location must be text or a list of text" % at)
    return rows


def load_all(path):
    """{NAME: rows} of a .py scored file (no schema check: use load() for one variable)."""
    return parse_py(path)


def load(path, var):
    """The rows of VAR (J = LinkedIn, B = boards) from a .py or .json scored file, schema-checked. Never runs code."""
    p = os.fspath(path)
    if p.lower().endswith(".json"):
        rows = parse_json(p)
    else:
        found = parse_py(p)
        if var not in found:
            raise ScoredFileError("%s does not define %s (wrong --var? J = LinkedIn, B = boards)" % (p, var))
        rows = found[var]
    return check_rows(rows, var, p)


def _plain(v, depth=0):
    """True for values whose repr() is a literal load() accepts."""
    if depth > MAX_DEPTH:
        return False
    if type(v) in (str, int, bool, type(None)):
        return True
    if type(v) is float:
        return math.isfinite(v)
    if type(v) is list:
        return all(_plain(x, depth + 1) for x in v)
    if type(v) is dict:
        return all(type(k) in (str, int, float, bool, type(None)) and _plain(x, depth + 1) for k, x in v.items())
    return False


def dump(rows, var, path):
    """Write rows as `VAR = [...]` (.py) or a JSON list (.json), in a form load() reads back."""
    p = os.fspath(path)
    if not (isinstance(var, str) and var.isidentifier() and not keyword.iskeyword(var)):
        raise ScoredFileError("bad variable name %r" % (var,))
    rows = list(rows)
    for n, r in enumerate(rows):
        if type(r) is not dict or not _plain(r):
            raise ScoredFileError("row %d is not plain data" % n)
    if p.lower().endswith(".json"):
        text = json.dumps(rows, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
    else:
        text = "%s = %r\n" % (var, rows)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
