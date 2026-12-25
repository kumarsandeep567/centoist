"""Privacy defaults in the vendored harness: the PyPI update check makes no network call unless the user opts in
with BH_UPDATE_CHECK=1 / true / on; the installed version falls back to the "centoist" distribution; the recorder
masks what is typed into one-time-code and sensitive-named fields. Offline: urlopen is mocked."""
import base64
import io
import json
import re
import shutil
import subprocess
from importlib.metadata import PackageNotFoundError

import pytest

from browser_harness import admin, helpers, recorder, telemetry


# --- update check ----------------------------------------------------------------------------------------------------
@pytest.fixture
def no_network(tmp_path, monkeypatch):
    """Cache in tmp_path; every urlopen call is recorded and answered with a made-up PyPI reply."""
    monkeypatch.setattr(admin, "VERSION_CACHE", tmp_path / "version.json")
    calls = []

    def urlopen(url, *a, **k):
        calls.append(url)
        return io.BytesIO(json.dumps({"info": {"version": "9.9.9"}}).encode())
    monkeypatch.setattr(admin.urllib.request, "urlopen", urlopen)
    return calls


@pytest.mark.parametrize("value", [None, "", "0", "false", "off", "yes", "enabled"])
def test_update_check_makes_no_call_unless_opted_in(no_network, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("BH_UPDATE_CHECK", raising=False)
    else:
        monkeypatch.setenv("BH_UPDATE_CHECK", value)
    assert admin._latest_release_tag() is None
    assert admin._latest_release_tag(force=True) is None
    cur, latest, newer = admin.check_for_update()
    assert (latest, newer) == (None, False)
    admin.print_update_banner(out=io.StringIO())
    assert no_network == []


@pytest.mark.parametrize("value", ["1", "true", "on", "TRUE", " On "])
def test_update_check_runs_when_opted_in(no_network, monkeypatch, value):
    monkeypatch.setenv("BH_UPDATE_CHECK", value)
    assert admin._latest_release_tag(force=True) == "9.9.9"
    assert no_network == [admin.PYPI_JSON]


# --- version fallback ------------------------------------------------------------------------------------------------
def _fake_version(name):
    if name == "centoist":
        return "1.2.3"
    raise PackageNotFoundError(name)


def test_admin_version_falls_back_to_centoist(monkeypatch):
    import importlib.metadata
    monkeypatch.setattr(importlib.metadata, "version", _fake_version)
    assert admin._version() == "1.2.3"


def test_telemetry_version_falls_back_to_centoist(monkeypatch):
    monkeypatch.setattr(telemetry, "version", _fake_version)
    assert telemetry._version() == "1.2.3"


def test_version_empty_when_neither_is_installed(monkeypatch):
    import importlib.metadata

    def missing(name):
        raise PackageNotFoundError(name)
    monkeypatch.setattr(importlib.metadata, "version", missing)
    monkeypatch.setattr(telemetry, "version", missing)
    assert admin._version() == ""
    assert telemetry._version() == ""


# --- recorder masking ------------------------------------------------------------------------------------------------
def _js_regex():
    m = re.search(r"return /(.+)/i\.test\(labels\.join", recorder._SENSITIVE_JS)
    assert m, "sensitive-name regex not found in recorder._SENSITIVE_JS"
    return re.compile(m.group(1), re.I)


@pytest.mark.parametrize("name", ["password", "confirm_password", "Passcode", "OTP", "otp", "One-time code",
                                  "onetime", "Verification code", "SSN", "Social Security Number", "passphrase"])
def test_sensitive_names_match(name):
    assert _js_regex().search(name), name


@pytest.mark.parametrize("name", ["Passport number", "What are you passionate about?", "compass", "Email", "First name"])
def test_ordinary_names_do_not_match(name):
    assert not _js_regex().search(name), name


def test_one_time_code_autocomplete_is_checked():
    assert "one-time-code" in recorder._SENSITIVE_JS
    assert "e.type==='password'" in recorder._SENSITIVE_JS


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_predicate_on_fake_elements():
    script = """
const f = %s;
const doc = {getElementById: () => null};
const el = o => Object.assign({ownerDocument: doc}, o);
console.log(JSON.stringify([
  f(el({type: 'text', autocomplete: 'one-time-code'})),
  f(el({type: 'text', autocomplete: 'off one-time-code'})),
  f(el({type: 'text', name: 'otp'})),
  f(el({type: 'text', placeholder: 'Verification code'})),
  f(el({type: 'text', id: 'ssn'})),
  f(el({type: 'password', name: 'x'})),
  f(el({type: 'text', name: 'email', autocomplete: 'email'})),
  f(el({type: 'text', placeholder: 'Passport number'})),
  f(el({type: 'text', name: 'q1'}), 'Your social security number'),
]));
""" % recorder._SENSITIVE_JS
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [True, True, True, True, True, True, False, False, True]


@pytest.mark.parametrize("ctx", [{"input": "text", "sensitive": True}, {"input": "password", "sensitive": False},
                                 {}])
def test_mask_hides_sensitive_text(ctx):
    assert recorder._mask("482913", ctx) == "\u2022" * 6


def test_mask_keeps_ordinary_text():
    assert recorder._mask("Alex Rivera", {"input": "text", "sensitive": False}) == "Alex Rivera"


def _capture(tmp_path, monkeypatch, ctx, helper, args):
    monkeypatch.setattr(helpers, "js", lambda expression: dict(ctx))
    monkeypatch.setattr(helpers, "cdp", lambda *a, **k: {"data": base64.b64encode(b"jpeg").decode()})
    recorder._capture(tmp_path, helper, args, {})
    return json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1])


def test_capture_masks_fill_input_into_a_one_time_code_field(tmp_path, monkeypatch):
    # the page-side predicate flagged the focused field (one-time-code / sensitive name): ctx.sensitive is true
    ev = _capture(tmp_path, monkeypatch, {"input": "text", "sensitive": True}, "fill_input", ("#code", "482913"))
    assert ev["text"] == "\u2022" * 6
    assert "482913" not in json.dumps(ev)


def test_capture_masks_type_text_into_a_sensitive_field(tmp_path, monkeypatch):
    ev = _capture(tmp_path, monkeypatch, {"input": "text", "sensitive": True}, "type_text", ("s3cret",))
    assert "s3cret" not in json.dumps(ev)


def test_capture_keeps_ordinary_text(tmp_path, monkeypatch):
    ev = _capture(tmp_path, monkeypatch, {"input": "text", "sensitive": False}, "fill_input", ("#name", "Alex"))
    assert ev["text"] == "Alex"


def test_sensitive_before_typing_checks_the_target_field(monkeypatch):
    monkeypatch.setattr(recorder, "recording_dir", lambda: "rec")
    seen = []

    def js(expression):
        seen.append(expression)
        return True
    monkeypatch.setattr(helpers, "js", js)
    assert recorder.sensitive_before_typing("fill_input", ("#otp",), {}) is True
    assert "one-time-code" in seen[-1] and '"#otp"' in seen[-1]
    monkeypatch.setattr(helpers, "js", lambda expression: False)
    assert recorder.sensitive_before_typing("fill_input", ("#name",), {}) is False


def test_sensitive_before_typing_fails_closed(monkeypatch):
    monkeypatch.setattr(recorder, "recording_dir", lambda: "rec")

    def broken(expression):
        raise RuntimeError("no page")
    monkeypatch.setattr(helpers, "js", broken)
    assert recorder.sensitive_before_typing("type_text", ("x",), {}) is True
