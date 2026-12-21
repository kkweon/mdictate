"""On-screen text in Korean, English and Chinese (Simplified), picked from the OS display language.

Korean on a Korean OS, Chinese on a Chinese one, English otherwise. The "Screen language"
setting (settings window, or MDICTATE_UI_LANGUAGE=ko|en|zh as its fallback) overrides it.
Every string shown to the user lives in STRINGS, so the languages stay in step: a key missing
from any language fails the tests (i18n_test.py).
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys

SUPPORTED = ("ko", "en", "zh")

STRINGS: dict[str, dict[str, str]] = {
    # Tray icon and menu
    "state.idle": {"ko": "대기 중", "en": "Ready", "zh": "就绪"},
    "state.recording": {"ko": "녹음 중", "en": "Recording", "zh": "录音中"},
    "state.transcribing": {"ko": "받아쓰는 중", "en": "Transcribing", "zh": "转写中"},
    "state.setup": {"ko": "API 키 필요 (설정 열기)", "en": "API key needed (open Settings)", "zh": "需要 API 密钥（打开设置）"},
    "tray.version": {"ko": "mdictate {version}", "en": "mdictate {version}", "zh": "mdictate {version}"},
    "tray.update": {
        "ko": "업데이트 {version} 설치 후 다시 시작",
        "en": "Install update {version} and restart",
        "zh": "安装 {version} 更新并重启",
    },
    "tray.settings": {"ko": "설정…", "en": "Settings…", "zh": "设置…"},
    "tray.log": {"ko": "로그 보기", "en": "Open log", "zh": "查看日志"},
    "tray.quit": {"ko": "종료", "en": "Quit", "zh": "退出"},
    "tray.update_ready": {
        "ko": "새 버전 {version}을 받았습니다. 다음에 켤 때 적용됩니다.",
        "en": "Version {version} downloaded. It applies the next time mdictate starts.",
        "zh": "已下载新版本 {version}，下次启动时生效。",
    },
    "summary.hold": {
        "ko": "{hotkey} 누른 채 말하기 · {model}",
        "en": "Hold {hotkey} and talk · {model}",
        "zh": "按住 {hotkey} 说话 · {model}",
    },
    "summary.toggle": {
        "ko": "{hotkey} 눌러서 시작/끝 · {model}",
        "en": "Press {hotkey} to start/stop · {model}",
        "zh": "按 {hotkey} 开始/结束 · {model}",
    },
    # Badge next to the cursor
    "badge.recording": {"ko": "듣는 중", "en": "Listening", "zh": "正在聆听"},
    "badge.transcribing": {"ko": "받아쓰는 중", "en": "Transcribing", "zh": "正在转写"},
    # Settings window
    "settings.title": {
        "ko": "mdictate {version} 설정",
        "en": "mdictate {version} settings",
        "zh": "mdictate {version} 设置",
    },
    "settings.new_key": {"ko": "새 키", "en": "New key", "zh": "新密钥"},
    "settings.check_key": {"ko": "키 확인", "en": "Test key", "zh": "测试密钥"},
    "settings.delete_key": {"ko": "저장된 키 삭제", "en": "Delete saved key", "zh": "删除已保存的密钥"},
    "settings.short_value": {"ko": "(짧은 값)", "en": "(short value)", "zh": "（值过短）"},
    "settings.key_from_settings": {
        "ko": "사용 중: 설정 창에 저장한 키 ({masked})",
        "en": "In use: key saved in this window ({masked})",
        "zh": "正在使用：在此窗口保存的密钥（{masked}）",
    },
    "settings.key_from_env": {
        "ko": "사용 중: 환경변수 MDICTATE_API_KEY 또는 GEMINI_API_KEY ({masked})",
        "en": "In use: MDICTATE_API_KEY or GEMINI_API_KEY environment variable ({masked})",
        "zh": "正在使用：环境变量 MDICTATE_API_KEY 或 GEMINI_API_KEY（{masked}）",
    },
    "settings.no_key": {"ko": "키 없음: 받아쓰기가 동작하지 않습니다", "en": "No key: dictation will not work", "zh": "未设置密钥：无法使用听写"},
    "settings.hotkey": {"ko": "단축키", "en": "Shortcut", "zh": "快捷键"},
    "settings.trigger": {"ko": "누르는 방식", "en": "How to press", "zh": "按键方式"},
    "settings.toggle": {"ko": "한 번 눌러 시작, 다시 눌러 끝", "en": "Press to start, press again to stop", "zh": "按一下开始，再按一下结束"},
    "settings.hold": {"ko": "누르는 동안 녹음", "en": "Record while held", "zh": "按住期间录音"},
    "settings.model": {"ko": "모델", "en": "Model", "zh": "模型"},
    "settings.model_hint": {
        "ko": "transcribe-1: 저렴 · live-1: 빠름(약 2배 가격) · 다른 모델 이름도 입력 가능",
        "en": "transcribe-1: cheaper · live-1: faster (about 2x the price) · any other model name works too",
        "zh": "transcribe-1：较便宜 · live-1：较快（价格约为 2 倍）· 也可输入其他模型名称",
    },
    "settings.mode": {"ko": "정리 방식", "en": "Cleanup", "zh": "整理方式"},
    "settings.smart": {"ko": "깔끔하게 (군말 제거)", "en": "Clean (drop filler words)", "zh": "简洁（去掉“嗯”“啊”等语气词）"},
    "settings.verbatim": {"ko": "들은 그대로", "en": "Word for word", "zh": "逐字记录"},
    "settings.languages": {"ko": "언어", "en": "Languages", "zh": "语言"},
    "settings.languages_hint": {
        "ko": "비우면 자동 감지 (한국어·영어 섞어 말해도 됨). 예: ko-KR, en-US",
        "en": "Empty = detect automatically (mixing languages is fine). Example: ko-KR, en-US",
        "zh": "留空则自动识别（一句话里混用多种语言也可以）。例如：zh-CN, en-US",
    },
    "settings.vocabulary": {"ko": "용어", "en": "Vocabulary", "zh": "专有词汇"},
    "settings.vocabulary_hint": {
        "ko": "정확히 받아써야 할 이름·영어 용어, 한 줄에 하나 (예: GitHub)",
        "en": "Names and terms to spell exactly, one per line (e.g. GitHub)",
        "zh": "需要准确写出的人名和术语，每行一个（例如 GitHub）",
    },
    "settings.beep": {"ko": "녹음 시작·끝 알림음", "en": "Beep when recording starts and stops", "zh": "开始和结束录音时播放提示音"},
    "settings.overlay": {
        "ko": "마우스 커서 옆에 상태 표시 (듣는 중 / 받아쓰는 중)",
        "en": "Show status next to the mouse cursor (listening / transcribing)",
        "zh": "在鼠标指针旁显示状态（正在聆听 / 正在转写）",
    },
    "settings.autostart": {"ko": "로그인할 때 자동 실행", "en": "Start when I sign in", "zh": "登录时自动启动"},
    "settings.tray": {"ko": "트레이 아이콘 표시", "en": "Show the tray icon", "zh": "显示托盘图标"},
    "settings.tray_hint": {
        "ko": "숨기면 mdictate를 한 번 더 실행해 설정을 엽니다. 다음에 켤 때 적용됩니다.",
        "en": "If hidden, run mdictate again to open settings. Applies the next time it starts.",
        "zh": "隐藏后，再次运行 mdictate 即可打开设置。下次启动时生效。",
    },
    "settings.ui_language": {"ko": "화면 언어", "en": "Screen language", "zh": "界面语言"},
    "settings.ui_auto": {"ko": "자동 (운영체제 언어)", "en": "Automatic (OS language)", "zh": "自动（跟随系统语言）"},
    "settings.cancel": {"ko": "취소", "en": "Cancel", "zh": "取消"},
    "settings.save": {"ko": "저장", "en": "Save", "zh": "保存"},
    "settings.press_keys": {"ko": "지금 원하는 키 조합을 누르세요…", "en": "Press the key combination now…", "zh": "请按下要使用的组合键…"},
    "settings.letter_only": {
        "ko": "글자 키 하나만으로는 쓸 수 없습니다. Ctrl·Alt·Win 같은 키와 함께 눌러 주세요.",
        "en": "A single letter key cannot be used. Press it together with Ctrl, Alt or Win.",
        "zh": "不能只用单个字母键，请与 Ctrl、Alt 或 Win 键组合使用。",
    },
    "settings.no_key_to_check": {"ko": "확인할 키가 없습니다.", "en": "There is no key to test.", "zh": "没有可测试的密钥。"},
    "settings.key_ok": {
        "ko": "키가 유효하고, 모델 {model} 을(를) 쓸 수 있습니다.",
        "en": "The key works and can use model {model}.",
        "zh": "密钥有效，可以使用模型 {model}。",
    },
    "settings.failed": {"ko": "실패: {error}", "en": "Failed: {error}", "zh": "失败：{error}"},
    "settings.nothing_saved": {
        "ko": "설정 창에 저장된 키가 없습니다.",
        "en": "No key is saved in this window.",
        "zh": "没有在此窗口保存的密钥。",
    },
    "settings.confirm_delete": {
        "ko": "설정 창에 저장한 키를 지웁니다. 환경변수 키가 있으면 그걸 씁니다. 지울까요?",
        "en": "Delete the key saved here? The environment variable key, if any, will be used. Delete it?",
        "zh": "要删除在此窗口保存的密钥吗？如果环境变量中设置了密钥，将改用该密钥。",
    },
    "settings.bad_hotkey": {
        "ko": "단축키 형식이 잘못됐습니다: {hotkey}",
        "en": "Invalid shortcut: {hotkey}",
        "zh": "快捷键格式无效：{hotkey}",
    },
    "settings.applied_now": {"ko": "실행 중인 앱에 바로 적용했습니다.", "en": "Applied to the running app.", "zh": "已立即应用到正在运行的 mdictate。"},
    "settings.applied_later": {
        "ko": "앱이 꺼져 있습니다. 다음에 켤 때 적용됩니다.",
        "en": "mdictate is not running. It applies the next time it starts.",
        "zh": "mdictate 未运行，将在下次启动时生效。",
    },
    "settings.saved": {"ko": "저장했습니다. {note}", "en": "Saved. {note}", "zh": "已保存。{note}"},
    # Settings window sections (redesign)
    "section.dictation": {"ko": "받아쓰기", "en": "Dictation", "zh": "听写"},
    "section.accuracy": {"ko": "인식 정확도", "en": "Accuracy", "zh": "识别准确度"},
    "section.key": {"ko": "Gemini API 키", "en": "Gemini API key", "zh": "Gemini API 密钥"},
    "section.general": {"ko": "일반", "en": "General", "zh": "常规"},
    "section.update": {"ko": "업데이트", "en": "Updates", "zh": "更新"},
    "settings.change": {"ko": "변경", "en": "Change", "zh": "更改"},
    "settings.new_key_hint": {
        "ko": "새 키를 붙여 넣으면 바뀝니다. 운영체제 비밀번호 저장소에 보관됩니다.",
        "en": "Paste a new key to replace it. It is kept in the OS password store.",
        "zh": "粘贴新密钥即可替换。密钥会安全地保存在系统凭据存储中。",
    },
    # Update row
    "update.current": {"ko": "현재 버전 {version}", "en": "Version {version}", "zh": "当前版本 {version}"},
    "update.check": {"ko": "업데이트 확인", "en": "Check for updates", "zh": "检查更新"},
    "update.checking": {"ko": "확인하는 중…", "en": "Checking…", "zh": "正在检查…"},
    "update.downloading": {"ko": "{version} 받는 중…", "en": "Downloading {version}…", "zh": "正在下载 {version}…"},
    "update.latest": {"ko": "최신 버전입니다", "en": "You're up to date", "zh": "已是最新版本"},
    "update.unavailable": {
        "ko": "설치 파일로 설치한 앱에서만 업데이트할 수 있습니다",
        "en": "Updates work only in the installed app",
        "zh": "只有通过安装程序安装的版本才能更新",
    },
    "update.app_off": {"ko": "mdictate가 꺼져 있습니다", "en": "mdictate is not running", "zh": "mdictate 未运行"},
    "update.ready": {"ko": "새 버전 {version}이 준비됐습니다", "en": "Version {version} is ready", "zh": "新版本 {version} 已准备好"},
    "update.apply": {"ko": "{version}(으)로 업데이트", "en": "Update to {version}", "zh": "更新到 {version}"},
    "update.applying": {
        "ko": "업데이트하는 중입니다. 잠시 뒤 다시 켜집니다.",
        "en": "Updating. mdictate restarts in a moment.",
        "zh": "正在更新，mdictate 稍后会重新启动。",
    },
    "update.failed": {
        "ko": "확인하지 못했습니다. 인터넷 연결을 확인해 주세요.",
        "en": "Couldn't check. Please check your internet connection.",
        "zh": "无法检查更新，请检查网络连接。",
    },
    "update.whats_new": {"ko": "변경 내역 보기", "en": "What's new", "zh": "更新内容"},
    "update.whats_new_title": {"ko": "mdictate 변경 내역", "en": "mdictate — what's new", "zh": "mdictate 更新内容"},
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
    """'ko', 'en' or 'zh': the override if it is supported, else the OS language if supported, else English."""
    override = override.strip().lower()[:2]
    if override in SUPPORTED:
        return override
    os_code = os_language.strip().lower()[:2]
    return os_code if os_code in SUPPORTED else "en"


OS_LANGUAGE = _os_language()
LANGUAGE = pick_language("", OS_LANGUAGE)


def set_language(preference: str) -> None:
    """Apply the "Screen language" setting: 'auto', 'ko', 'en' or 'zh'."""
    global LANGUAGE
    LANGUAGE = pick_language("" if preference == "auto" else preference, OS_LANGUAGE)


def font_for_language(default: str) -> str:
    """`default`, or on Windows a font that has simplified Chinese glyphs when the screen is Chinese.

    The default fonts (Segoe UI, Malgun Gothic) lack most simplified Chinese characters.
    """
    return "Microsoft YaHei UI" if LANGUAGE == "zh" and sys.platform == "win32" else default


def t(key: str, **values) -> str:
    """The text for `key` in the current language, with {placeholders} filled in."""
    return STRINGS[key][LANGUAGE].format(**values)
