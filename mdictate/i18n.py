"""On-screen text in Korean and English, picked from the operating system's display language.

Korean when the OS display language is Korean, English otherwise. The "Screen language"
setting (settings window, or MDICTATE_UI_LANGUAGE=ko|en as its fallback) overrides it. Every string shown to the user lives in STRINGS, so both languages stay in step:
a key missing from either language fails the tests (i18n_test.py).
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys

SUPPORTED = ("ko", "en")

STRINGS: dict[str, dict[str, str]] = {
    # Tray icon and menu
    "state.idle": {"ko": "대기 중", "en": "Ready"},
    "state.recording": {"ko": "녹음 중", "en": "Recording"},
    "state.transcribing": {"ko": "받아쓰는 중", "en": "Transcribing"},
    "state.setup": {"ko": "API 키 필요 (설정 열기)", "en": "API key needed (open Settings)"},
    "tray.version": {"ko": "mdictate {version}", "en": "mdictate {version}"},
    "tray.update": {"ko": "업데이트 {version} 설치 후 다시 시작", "en": "Install update {version} and restart"},
    "tray.settings": {"ko": "설정…", "en": "Settings…"},
    "tray.log": {"ko": "로그 보기", "en": "Open log"},
    "tray.quit": {"ko": "종료", "en": "Quit"},
    "tray.update_ready": {"ko": "새 버전 {version}을 받았습니다. 다음에 켤 때 적용됩니다.",
                          "en": "Version {version} downloaded. It applies the next time mdictate starts."},
    "summary.hold": {"ko": "{hotkey} 누른 채 말하기 · {model}", "en": "Hold {hotkey} and talk · {model}"},
    "summary.toggle": {"ko": "{hotkey} 눌러서 시작/끝 · {model}", "en": "Press {hotkey} to start/stop · {model}"},
    # Badge next to the cursor
    "badge.recording": {"ko": "듣는 중", "en": "Listening"},
    "badge.transcribing": {"ko": "받아쓰는 중", "en": "Transcribing"},
    # Settings window
    "settings.title": {"ko": "mdictate {version} 설정", "en": "mdictate {version} settings"},
    "settings.version": {"ko": "버전 {version}", "en": "Version {version}"},
    "settings.key_section": {"ko": "Gemini API 키", "en": "Gemini API key"},
    "settings.new_key": {"ko": "새 키", "en": "New key"},
    "settings.check_key": {"ko": "키 확인", "en": "Test key"},
    "settings.delete_key": {"ko": "저장된 키 삭제", "en": "Delete saved key"},
    "settings.key_hint": {"ko": "키는 운영체제 비밀번호 저장소에 저장됩니다. 비워 두면 기존 키를 그대로 씁니다.",
                          "en": "The key is kept in the OS password store. Leave empty to keep the current key."},
    "settings.short_value": {"ko": "(짧은 값)", "en": "(short value)"},
    "settings.key_from_settings": {"ko": "사용 중: 설정 창에 저장한 키 ({masked})",
                                   "en": "In use: key saved in this window ({masked})"},
    "settings.key_from_env": {"ko": "사용 중: 환경변수 MDICTATE_API_KEY 또는 GEMINI_API_KEY ({masked})",
                              "en": "In use: MDICTATE_API_KEY or GEMINI_API_KEY environment variable ({masked})"},
    "settings.no_key": {"ko": "키 없음: 받아쓰기가 동작하지 않습니다", "en": "No key: dictation will not work"},
    "settings.hotkey_section": {"ko": "단축키", "en": "Shortcut"},
    "settings.hotkey": {"ko": "단축키", "en": "Shortcut"},
    "settings.capture": {"ko": "새 단축키 입력", "en": "Record new shortcut"},
    "settings.default": {"ko": "기본값: {value}", "en": "Default: {value}"},
    "settings.trigger": {"ko": "누르는 방식", "en": "How to press"},
    "settings.toggle": {"ko": "한 번 눌러 시작, 다시 눌러 끝", "en": "Press to start, press again to stop"},
    "settings.hold": {"ko": "누르는 동안 녹음", "en": "Record while held"},
    "settings.dictation_section": {"ko": "받아쓰기", "en": "Dictation"},
    "settings.model": {"ko": "모델", "en": "Model"},
    "settings.model_hint": {"ko": "transcribe-1: 저렴 · live-1: 빠름(약 2배 가격) · 다른 모델 이름도 입력 가능",
                            "en": "transcribe-1: cheaper · live-1: faster (about 2x the price) · any other model name works too"},
    "settings.mode": {"ko": "정리 방식", "en": "Cleanup"},
    "settings.smart": {"ko": "깔끔하게 (군말 제거)", "en": "Clean (drop filler words)"},
    "settings.verbatim": {"ko": "들은 그대로", "en": "Word for word"},
    "settings.languages": {"ko": "언어", "en": "Languages"},
    "settings.languages_hint": {"ko": "비우면 자동 감지 (한국어·영어 섞어 말해도 됨). 예: ko-KR, en-US",
                                "en": "Empty = detect automatically (mixing languages is fine). Example: ko-KR, en-US"},
    "settings.vocabulary": {"ko": "용어", "en": "Vocabulary"},
    "settings.vocabulary_hint": {"ko": "정확히 받아써야 할 이름·영어 용어, 한 줄에 하나 (예: GitHub)",
                                 "en": "Names and terms to spell exactly, one per line (e.g. GitHub)"},
    "settings.other_section": {"ko": "기타", "en": "Other"},
    "settings.beep": {"ko": "녹음 시작·끝 알림음", "en": "Beep when recording starts and stops"},
    "settings.overlay": {"ko": "마우스 커서 옆에 상태 표시 (듣는 중 / 받아쓰는 중)",
                         "en": "Show status next to the mouse cursor (listening / transcribing)"},
    "settings.autostart": {"ko": "로그인할 때 자동 실행", "en": "Start when I sign in"},
    "settings.tray": {"ko": "트레이 아이콘 표시", "en": "Show the tray icon"},
    "settings.tray_hint": {"ko": "숨기면 mdictate를 한 번 더 실행해 설정을 엽니다. 다음에 켤 때 적용됩니다.",
                           "en": "If hidden, run mdictate again to open settings. Applies the next time it starts."},
    "settings.ui_language": {"ko": "화면 언어", "en": "Screen language"},
    "settings.ui_auto": {"ko": "자동 (운영체제 언어)", "en": "Automatic (OS language)"},
    "settings.file": {"ko": "설정 파일: {path}", "en": "Settings file: {path}"},
    "settings.cancel": {"ko": "취소", "en": "Cancel"},
    "settings.save": {"ko": "저장", "en": "Save"},
    "settings.press_keys": {"ko": "지금 원하는 키 조합을 누르세요…", "en": "Press the key combination now…"},
    "settings.letter_only": {"ko": "글자 키 하나만으로는 쓸 수 없습니다. Ctrl·Alt·Win 같은 키와 함께 눌러 주세요.",
                             "en": "A single letter key cannot be used. Press it together with Ctrl, Alt or Win."},
    "settings.no_key_to_check": {"ko": "확인할 키가 없습니다.", "en": "There is no key to test."},
    "settings.key_ok": {"ko": "키가 유효하고, 모델 {model} 을(를) 쓸 수 있습니다.",
                        "en": "The key works and can use model {model}."},
    "settings.failed": {"ko": "실패: {error}", "en": "Failed: {error}"},
    "settings.nothing_saved": {"ko": "설정 창에 저장된 키가 없습니다.", "en": "No key is saved in this window."},
    "settings.confirm_delete": {"ko": "설정 창에 저장한 키를 지웁니다. 환경변수 키가 있으면 그걸 씁니다. 지울까요?",
                                "en": "Delete the key saved here? The environment variable key, if any, will be used. Delete it?"},
    "settings.bad_hotkey": {"ko": "단축키 형식이 잘못됐습니다: {hotkey}", "en": "Invalid shortcut: {hotkey}"},
    "settings.applied_now": {"ko": "실행 중인 앱에 바로 적용했습니다.", "en": "Applied to the running app."},
    "settings.applied_later": {"ko": "앱이 꺼져 있습니다. 다음에 켤 때 적용됩니다.",
                               "en": "mdictate is not running. It applies the next time it starts."},
    "settings.saved": {"ko": "저장했습니다. {note}", "en": "Saved. {note}"},
}


def _os_language() -> str:
    """The OS display language as a tag like 'ko-KR' or 'en-US' ('' if unknown)."""
    if sys.platform == "win32":
        import locale

        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return locale.windows_locale.get(lang_id, "").replace("_", "-")
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=2).stdout
            return out.replace("(", "").replace('"', "").split(",")[0].strip()
        except Exception:
            return ""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(name):
            return os.environ[name]
    return ""


def pick_language(override: str = "", os_language: str = "") -> str:
    """'ko' or 'en': the override if it is supported, else Korean for a Korean OS, else English."""
    override = override.strip().lower()[:2]
    if override in SUPPORTED:
        return override
    return "ko" if os_language.lower().startswith("ko") else "en"


OS_LANGUAGE = _os_language()
LANGUAGE = pick_language("", OS_LANGUAGE)


def set_language(preference: str) -> None:
    """Apply the "Screen language" setting: 'auto', 'ko' or 'en'."""
    global LANGUAGE
    LANGUAGE = pick_language("" if preference == "auto" else preference, OS_LANGUAGE)


def t(key: str, **values) -> str:
    """The text for `key` in the current language, with {placeholders} filled in."""
    return STRINGS[key][LANGUAGE].format(**values)
