"""Settings priority: settings window > environment/.env > defaults."""

import json

import pytest

from mdictate import config


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "load_env_fallback", lambda env_file=None: None)
    store = {}
    monkeypatch.setattr(config, "get_stored_api_key", lambda: store.get("key", ""))
    for name in list(config.ENV_NAMES.values()) + list(config.API_KEY_ENV_NAMES):
        monkeypatch.delenv(name, raising=False)
    return tmp_path, store


def test_defaults_without_anything(isolated):
    s = config.resolve(require_key=False)
    assert s.api_key == "" and s.api_key_source == ""
    assert s.model == config.DEFAULT_MODEL and s.trigger == "hold"
    with pytest.raises(SystemExit):
        config.resolve(require_key=True)


def test_environment_is_the_fallback(isolated, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setenv("MDICTATE_HOTKEY", "<ctrl>+<alt>+d")
    s = config.resolve()
    assert (s.api_key, s.api_key_source, s.hotkey) == ("env-key", "environment", "<ctrl>+<alt>+d")


def test_settings_window_wins_over_environment(isolated, monkeypatch):
    path, store = isolated
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setenv("MDICTATE_HOTKEY", "<ctrl>+<alt>+d")
    store["key"] = "saved-key"
    config.write_user_settings({"hotkey": "<cmd>+j", "vocabulary": ["GitHub", "Gemini"], "model": ""})
    saved = json.loads((path / "settings.json").read_text(encoding="utf-8"))
    assert "model" not in saved  # empty values are not saved, so the fallback applies
    s = config.resolve()
    assert (s.api_key, s.api_key_source, s.hotkey) == ("saved-key", "settings", "<cmd>+j")
    assert s.vocabulary == ["GitHub", "Gemini"]
    fb = config.resolve(use_saved=False)
    assert (fb.api_key, fb.hotkey) == ("env-key", "<ctrl>+<alt>+d")


def test_app_specific_key_wins_over_shared_key(isolated, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "shared-key")
    monkeypatch.setenv("MDICTATE_API_KEY", "app-key")
    assert config.resolve().api_key == "app-key"