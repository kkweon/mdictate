"""Behaviour of on-screen language selection (i18n.py)."""

import re

from mdictate import i18n


def test_given_korean_windows_when_language_picked_then_screens_are_korean():
    # Given: Windows display language is Korean, no override
    # When: the language is picked
    lang = i18n.pick_language(override="", os_language="ko-KR")

    # Then: Korean
    assert lang == "ko"


def test_given_chinese_os_when_language_picked_then_screens_are_chinese():
    # Given: Windows display language is Chinese (mainland or Taiwan), no override
    os_languages = ["zh-CN", "zh-TW"]

    # When: the language is picked for each
    langs = [i18n.pick_language(override="", os_language=o) for o in os_languages]

    # Then: Chinese (Simplified) for both
    assert langs == ["zh", "zh"]


def test_given_english_or_other_os_language_when_language_picked_then_screens_are_english():
    # Given: English, French, or an unknown display language
    os_languages = ["en-US", "fr-FR", ""]

    # When: the language is picked for each
    langs = [i18n.pick_language(override="", os_language=o) for o in os_languages]

    # Then: English for all of them
    assert langs == ["en", "en", "en"]


def test_given_setting_when_language_picked_then_it_wins_over_the_os():
    # Given: an English OS with the setting "ko" (and a Korean OS with "EN")
    # When: the language is picked
    to_korean = i18n.pick_language(override="ko", os_language="en-US")
    to_english = i18n.pick_language(override="EN", os_language="ko-KR")

    # Then: the override is used
    assert (to_korean, to_english) == ("ko", "en")


def test_given_unsupported_setting_when_language_picked_then_os_language_is_used():
    # Given: a setting for a language the app does not have
    # When: the language is picked on a Korean OS
    lang = i18n.pick_language(override="fr", os_language="ko-KR")

    # Then: the OS language decides
    assert lang == "ko"


def test_given_every_screen_text_when_checked_then_every_language_exists_with_the_same_placeholders():
    # Given: all on-screen strings
    # When: each key is checked in Korean, English and Chinese
    problems = []
    for key, by_lang in i18n.STRINGS.items():
        if set(by_lang) != set(i18n.SUPPORTED):
            problems.append(f"{key}: languages {sorted(by_lang)}")
            continue
        holes = {lang: set(re.findall(r"{(\w+)}", text)) for lang, text in by_lang.items()}
        if len({frozenset(h) for h in holes.values()}) != 1:
            problems.append(f"{key}: placeholders {holes}")

    # Then: every key has every language and the same {placeholders}
    assert problems == []


def test_given_english_selected_when_text_requested_then_english_is_returned_with_values_filled(monkeypatch):
    # Given: the app runs in English
    monkeypatch.setattr(i18n, "LANGUAGE", "en")

    # When: the settings window title is requested
    title = i18n.t("settings.title", version="0.2.0")

    # Then: English text with the version filled in
    assert title == "mdictate 0.2.0 settings"


def test_given_korean_os_when_screen_language_set_to_english_then_text_switches_and_auto_restores_korean(monkeypatch):
    # Given: a Korean OS
    monkeypatch.setattr(i18n, "OS_LANGUAGE", "ko-KR")

    # When: the setting is English, then back to automatic
    i18n.set_language("en")
    english = i18n.t("tray.quit")
    i18n.set_language("auto")
    automatic = i18n.t("tray.quit")

    # Then: English first, then Korean again from the OS
    assert (english, automatic) == ("Quit", "종료")


def test_given_app_source_when_scanned_then_every_text_it_asks_for_exists():
    # Given: every fixed t("key") call in the app's modules
    import pathlib

    source = "".join(p.read_text(encoding="utf-8") for p in pathlib.Path(i18n.__file__).parent.glob("*.py")
                     if not p.name.endswith("_test.py"))
    asked = set(re.findall(r"(?<![\w.])t\(\s*[\"']([\w.]+)[\"']", source))

    # When: each key is looked up
    missing = sorted(key for key in asked if key not in i18n.STRINGS)

    # Then: none is missing (a missing one would crash that screen)
    assert asked and missing == []


def test_given_chinese_setting_when_text_requested_then_chinese_is_returned(monkeypatch):
    # Given: an English OS with the screen language set to Chinese
    monkeypatch.setattr(i18n, "OS_LANGUAGE", "en-US")
    i18n.set_language("zh")

    # When: tray and badge text is requested
    texts = (i18n.t("tray.quit"), i18n.t("badge.recording"))
    i18n.set_language("auto")

    # Then: Chinese text
    assert texts == ("退出", "正在聆听")


def test_given_chinese_screen_on_windows_when_font_picked_then_a_font_with_chinese_glyphs_is_used(monkeypatch):
    # Given: Windows, with the screen in Chinese and then in Korean
    monkeypatch.setattr(i18n.sys, "platform", "win32")

    # When: the font is picked for each
    monkeypatch.setattr(i18n, "LANGUAGE", "zh")
    chinese = i18n.font_for_language("Malgun Gothic")
    monkeypatch.setattr(i18n, "LANGUAGE", "ko")
    korean = i18n.font_for_language("Malgun Gothic")

    # Then: a Chinese font for Chinese, the given font otherwise
    assert (chinese, korean) == ("Microsoft YaHei UI", "Malgun Gothic")
