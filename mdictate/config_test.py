"""Behaviour of settings resolution (config.py): settings window > environment/.env > defaults."""

import json

import pytest

from mdictate import config


@pytest.fixture
def clean_machine(tmp_path, monkeypatch):
    """No settings file, no saved key, no relevant environment variables, no .env."""
    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "load_env_fallback", lambda env_file=None: None)
    password_store = {}
    monkeypatch.setattr(config, "get_stored_api_key", lambda: password_store.get("key", ""))
    for name in list(config.ENV_NAMES.values()) + list(config.API_KEY_ENV_NAMES):
        monkeypatch.delenv(name, raising=False)
    return tmp_path, password_store


def test_given_nothing_configured_when_settings_resolved_then_defaults_apply_and_key_is_missing(clean_machine):
    # Given: a clean machine (fixture)
    # When: settings are resolved
    s = config.resolve(require_key=False)

    # Then: built-in defaults (press once to start, again to stop), no key, and a key-requiring start refuses
    assert (s.model, s.trigger, s.api_key, s.api_key_source) == (config.DEFAULT_MODEL, "toggle", "", "")
    with pytest.raises(SystemExit):
        config.resolve(require_key=True)


def test_given_only_environment_variables_when_settings_resolved_then_they_are_used(clean_machine, monkeypatch):
    # Given: the shared key and a hotkey in the environment
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setenv("MDICTATE_HOTKEY", "<ctrl>+<alt>+d")

    # When: settings are resolved
    s = config.resolve()

    # Then: both come from the environment
    assert (s.api_key, s.api_key_source, s.hotkey) == ("env-key", "environment", "<ctrl>+<alt>+d")


def test_given_app_key_and_shared_key_when_settings_resolved_then_app_key_wins(clean_machine, monkeypatch):
    # Given: both the shared GEMINI_API_KEY and this app's own MDICTATE_API_KEY
    monkeypatch.setenv("GEMINI_API_KEY", "shared-key")
    monkeypatch.setenv("MDICTATE_API_KEY", "app-key")

    # When: settings are resolved
    s = config.resolve()

    # Then: the app-specific key is used
    assert s.api_key == "app-key"


def test_given_settings_window_values_when_settings_resolved_then_they_win_over_environment(clean_machine, monkeypatch):
    # Given: environment values, plus a key and hotkey saved from the settings window
    _, password_store = clean_machine
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setenv("MDICTATE_HOTKEY", "<ctrl>+<alt>+d")
    password_store["key"] = "saved-key"
    config.write_user_settings({"hotkey": "<cmd>+j", "vocabulary": ["GitHub", "Gemini"]})

    # When: settings are resolved
    s = config.resolve()

    # Then: the settings-window values are used
    assert (s.api_key, s.api_key_source, s.hotkey) == ("saved-key", "settings", "<cmd>+j")
    assert s.vocabulary == ["GitHub", "Gemini"]

    # And: the fallback view (what applies if the window is cleared) still shows the environment
    fallback = config.resolve(use_saved=False)
    assert (fallback.api_key, fallback.hotkey) == ("env-key", "<ctrl>+<alt>+d")


def test_given_empty_field_in_settings_window_when_saved_then_it_is_not_stored_so_fallback_keeps_applying(clean_machine):
    # Given: the settings window leaves the model field empty
    path, _ = clean_machine

    # When: the settings are saved
    config.write_user_settings({"model": "", "hotkey": "<cmd>+j"})

    # Then: settings.json holds only the filled field
    assert json.loads((path / "settings.json").read_text(encoding="utf-8")) == {"hotkey": "<cmd>+j"}


def test_given_screen_language_saved_in_settings_window_when_resolved_then_it_beats_the_environment(clean_machine, monkeypatch):
    # Given: MDICTATE_UI_LANGUAGE=en in the environment, but Korean chosen in the settings window
    monkeypatch.setenv("MDICTATE_UI_LANGUAGE", "en")
    config.write_user_settings({"ui_language": "ko"})

    # When: settings are resolved
    s = config.resolve(require_key=False)

    # Then: Korean from the settings window; the environment is only the fallback
    assert s.ui_language == "ko"
    assert config.resolve(require_key=False, use_saved=False).ui_language == "en"


def test_given_unknown_screen_language_when_resolved_then_it_falls_back_to_automatic(clean_machine, monkeypatch):
    # Given: a language the app does not have
    monkeypatch.setenv("MDICTATE_UI_LANGUAGE", "fr")

    # When: settings are resolved
    s = config.resolve(require_key=False)

    # Then: automatic (follow the OS)
    assert s.ui_language == "auto"


def test_given_chinese_screen_language_saved_when_resolved_then_chinese_is_kept(clean_machine):
    # Given: Chinese chosen as the screen language in the settings window
    config.write_user_settings({"ui_language": "zh"})

    # When: settings are resolved
    s = config.resolve(require_key=False)

    # Then: Chinese, not reset to automatic
    assert s.ui_language == "zh"
