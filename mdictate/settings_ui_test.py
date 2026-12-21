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


def _english(monkeypatch):
    monkeypatch.setattr(i18n, "LANGUAGE", "en")


def test_given_no_new_version_when_update_row_shown_then_only_version_and_check_button_appear(monkeypatch):
    # Given: the app checked and is up to date
    _english(monkeypatch)

    # When: the row is drawn
    view = settings_ui.update_view("latest", "0.2.0")

    # Then: version + "up to date", and a check button (no update button)
    assert view == settings_ui.UpdateView("Version 0.2.0 · You're up to date", "Check for updates", True, "")


def test_given_new_version_downloaded_when_update_row_shown_then_update_button_appears(monkeypatch):
    # Given: version 0.3.0 was found and downloaded in the background
    _english(monkeypatch)

    # When: the row is drawn
    view = settings_ui.update_view("ready 0.3.0", "0.2.0")

    # Then: an enabled "Update to 0.3.0" button that installs that version
    assert (view.button, view.enabled, view.version) == ("Update to 0.3.0", True, "0.3.0")


def test_given_check_or_download_running_when_update_row_shown_then_button_waits(monkeypatch):
    # Given: a check, then a download, in progress
    _english(monkeypatch)

    # When: the row is drawn for each
    views = [settings_ui.update_view(s, "0.2.0") for s in ("checking", "downloading 0.3.0")]

    # Then: progress text and a disabled button
    assert [(v.text, v.enabled) for v in views] == [("Checking…", False), ("Downloading 0.3.0…", False)]


def test_given_app_not_running_or_run_from_source_when_update_row_shown_then_no_check_is_offered(monkeypatch):
    # Given: the app is off (no reply), or it runs from source code (not installed)
    _english(monkeypatch)

    # When: the row is drawn
    off, source = settings_ui.update_view(None, "0.2.0"), settings_ui.update_view("unavailable", "0.2.0")

    # Then: the reason is shown and the button is disabled
    assert (off.text, off.enabled) == ("Version 0.2.0 · mdictate is not running", False)
    assert (source.text, source.enabled) == ("Version 0.2.0 · Updates work only in the installed app", False)
