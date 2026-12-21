"""Behaviour of on-screen language selection (i18n.py)."""

import re

from mdictate import i18n


def test_given_korean_windows_when_language_picked_then_screens_are_korean():
    # Given: Windows display language is Korean, no override
    # When: the language is picked
    lang = i18n.pick_language(override="", os_language="ko-KR")

    # Then: Korean
    assert lang == "ko"


def test_given_english_or_other_os_language_when_language_picked_then_screens_are_english():
    # Given: English, Chinese, or an unknown display language
    os_languages = ["en-US", "zh-CN", ""]

    # When: the language is picked for each
    langs = [i18n.pick_language(override="", os_language=o) for o in os_languages]

    # Then: English for all of them
    assert langs == ["en", "en", "en"]


def test_given_override_when_language_picked_then_it_wins_over_the_os():
    # Given: an English OS but MDICTATE_UI_LANGUAGE=ko (and a Korean OS with an override of EN)
    # When: the language is picked
    to_korean = i18n.pick_language(override="ko", os_language="en-US")
    to_english = i18n.pick_language(override="EN", os_language="ko-KR")

    # Then: the override is used
    assert (to_korean, to_english) == ("ko", "en")


def test_given_unsupported_override_when_language_picked_then_os_language_is_used():
    # Given: an override for a language the app does not have
    # When: the language is picked on a Korean OS
    lang = i18n.pick_language(override="fr", os_language="ko-KR")

    # Then: the OS language decides
    assert lang == "ko"


def test_given_every_screen_text_when_checked_then_both_languages_exist_with_the_same_placeholders():
    # Given: all on-screen strings
    # When: each key is checked in Korean and English
    problems = []
    for key, by_lang in i18n.STRINGS.items():
        if set(by_lang) != set(i18n.SUPPORTED):
            problems.append(f"{key}: languages {sorted(by_lang)}")
            continue
        holes = {lang: set(re.findall(r"{(\w+)}", text)) for lang, text in by_lang.items()}
        if holes["ko"] != holes["en"]:
            problems.append(f"{key}: placeholders {holes}")

    # Then: every key has both languages and the same {placeholders}
    assert problems == []


def test_given_english_selected_when_text_requested_then_english_is_returned_with_values_filled(monkeypatch):
    # Given: the app runs in English
    monkeypatch.setattr(i18n, "LANGUAGE", "en")

    # When: the settings window title is requested
    title = i18n.t("settings.title", version="0.2.0")

    # Then: English text with the version filled in
    assert title == "mdictate 0.2.0 settings"
