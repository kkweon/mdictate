"""Behaviour of the settings window (settings_ui.py) that does not need a screen."""

from mdictate import config, i18n, settings_ui


def test_given_every_environment_setting_when_settings_window_checked_then_it_can_edit_each_one():
    # Given: every setting that has an MDICTATE_* environment variable
    env_settings = set(config.ENV_NAMES)

    # When: the window's editable fields are listed
    window_fields = set(settings_ui.FIELDS)

    # Then: the two lists match, so no setting is reachable only through an environment variable
    assert env_settings - window_fields == set(), "add these to the settings window"
    assert window_fields - env_settings == set(), "give these an environment-variable fallback"


def test_given_each_screen_language_choice_when_listed_then_auto_korean_and_english_are_offered():
    # Given / When: the choices in the "Screen language" box
    choices = list(settings_ui.UI_LANGUAGES)

    # Then: automatic first, then every supported language
    assert choices == ["auto", *i18n.SUPPORTED]
