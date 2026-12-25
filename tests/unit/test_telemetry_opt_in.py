"""Telemetry is off unless the user opts in (BH_TELEMETRY=1 / true / on, or `browser-harness telemetry enable`),
and BH_TELEMETRY set to anything else turns it off even after an opt-in. Nothing is sent while it is off."""
from unittest.mock import patch

import pytest

from browser_harness import telemetry


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.delenv("BH_TELEMETRY", raising=False)
    monkeypatch.setattr(telemetry, "_config_dir", lambda: tmp_path)
    return tmp_path


def test_off_by_default(isolated):
    assert telemetry.is_enabled() is False
    assert not (isolated / "telemetry.json").exists()


@pytest.mark.parametrize("value", ["1", "true", "on", "TRUE", "On"])
def test_env_opt_in(monkeypatch, value):
    monkeypatch.setenv("BH_TELEMETRY", value)
    assert telemetry.is_enabled() is True


@pytest.mark.parametrize("value", ["0", "false", "off", "yes", "", "enabled"])
def test_any_other_env_value_is_off_even_after_enable(monkeypatch, value):
    telemetry.set_enabled(True)
    monkeypatch.setenv("BH_TELEMETRY", value)
    assert telemetry.is_enabled() is False
    assert telemetry.status()["disabled_by_env"] is True


def test_enable_and_disable_through_config():
    assert telemetry.set_enabled(True)["enabled"] is True
    assert telemetry.set_enabled(False)["enabled"] is False


def test_capture_sends_nothing_while_off(monkeypatch):
    with patch.object(telemetry, "_send_detached") as send:
        telemetry.capture("cli_run", {"command": "x"})
        monkeypatch.setenv("BH_TELEMETRY", "0")
        telemetry.capture("cli_run", {"command": "x"})
    send.assert_not_called()


def test_capture_sends_once_opted_in(monkeypatch):
    monkeypatch.setenv("BH_TELEMETRY", "1")
    with patch.object(telemetry, "_send_detached") as send:
        telemetry.capture("cli_run", {"command": "x"})
    send.assert_called_once()
