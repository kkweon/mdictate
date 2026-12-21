"""Settings.

Where each value comes from, first match wins:
  1. The settings window: settings.json in the user config folder; the API key in the OS
     password store (Windows Credential Manager, macOS Keychain, Linux Secret Service).
  2. Environment variables, then a .env file (fallback defaults).
  3. Built-in defaults.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .hotkey import DEFAULT_HOTKEY

DEFAULT_MODEL = "gemini-transcribe-1"
APP_ID = "mdictate"
KEYRING_SERVICE = APP_ID
KEYRING_USER = "GEMINI_API_KEY"

API_KEY_ENV_NAMES = ("MDICTATE_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")  # first set one wins

# settings.json key -> environment variable
ENV_NAMES = {
    "model": "MDICTATE_MODEL",
    "mode": "MDICTATE_MODE",
    "languages": "MDICTATE_LANGUAGES",
    "vocabulary": "MDICTATE_VOCABULARY",
    "hotkey": "MDICTATE_HOTKEY",
    "trigger": "MDICTATE_TRIGGER",
    "beep": "MDICTATE_BEEP",
    "overlay": "MDICTATE_OVERLAY",
    "tray": "MDICTATE_TRAY",
    "ui_language": "MDICTATE_UI_LANGUAGE",
}


def _split(value: str | list | None) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in {"0", "false", "no", "off"}


# Storage -------------------------------------------------------------------------
def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_ID


def settings_file() -> Path:
    return config_dir() / "settings.json"


def read_user_settings() -> dict:
    try:
        return json.loads(settings_file().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def write_user_settings(values: dict) -> None:
    """Save non-secret settings. Empty values are dropped so the fallback applies."""
    clean = {k: v for k, v in values.items() if k in ENV_NAMES and v not in ("", None, [])}
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_stored_api_key() -> str:
    try:
        import keyring

        return keyring.get_password(KEYRING_SERVICE, KEYRING_USER) or ""
    except Exception:
        return ""


def set_stored_api_key(key: str) -> None:
    import keyring

    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key.strip())


def delete_stored_api_key() -> None:
    try:
        import keyring

        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
    except Exception:
        pass


def load_env_fallback(env_file: str | os.PathLike[str] | None = None) -> None:
    # Real environment variables win over .env (override=False).
    candidates = [Path(env_file)] if env_file else [Path.cwd() / ".env", Path(__file__).resolve().parents[1] / ".env"]
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)
            break


# Settings --------------------------------------------------------------------------
@dataclass
class Settings:
    api_key: str
    model: str = DEFAULT_MODEL
    mode: str = "smart"
    languages: list[str] = field(default_factory=list)
    vocabulary: list[str] = field(default_factory=list)
    hotkey: str = DEFAULT_HOTKEY
    trigger: str = "toggle"  # press once to start, again to stop; "hold" = talk while held
    beep: bool = True
    overlay: bool = True
    tray: bool = True
    ui_language: str = "auto"  # "auto" (OS display language), "ko", "en" or "zh"
    api_key_source: str = ""  # "settings", "environment" or "" (none)

    @property
    def backend_kind(self) -> str:
        """Which API path a model needs: live streaming, transcribe, or generic prompt."""
        name = self.model.lower()
        if "live" in name:
            return "live"
        if "transcribe" in name:
            return "transcribe"
        return "generic"


def resolve(require_key: bool = True, env_file=None, use_saved: bool = True) -> Settings:
    """Merge settings window > environment/.env > defaults.

    use_saved=False gives the fallback alone (what applies if the settings window is cleared).
    """
    load_env_fallback(env_file)
    user = read_user_settings() if use_saved else {}

    def pick(name: str, default):
        if user.get(name) not in (None, "", []):
            return user[name]
        env = os.environ.get(ENV_NAMES[name])
        return env if env not in (None, "") else default

    stored = get_stored_api_key() if use_saved else ""
    # MDICTATE_API_KEY: a key for this app only; GEMINI_API_KEY / GOOGLE_API_KEY: the shared convention.
    env_key = next((os.environ[n] for n in API_KEY_ENV_NAMES if os.environ.get(n)), "")
    api_key, source = (stored, "settings") if stored else ((env_key, "environment") if env_key else ("", ""))
    if require_key and not api_key:
        raise SystemExit("No Gemini API key. Add one in the settings window, or set MDICTATE_API_KEY or GEMINI_API_KEY.")

    mode = str(pick("mode", "smart")).strip().lower()
    if mode not in {"smart", "verbatim"}:
        raise SystemExit(f"mode must be smart or verbatim, got {mode!r}")
    trigger = str(pick("trigger", "toggle")).strip().lower()
    ui_language = str(pick("ui_language", "auto")).strip().lower()[:2]
    ui_language = ui_language if ui_language in {"ko", "en", "zh"} else "auto"
    if trigger not in {"hold", "toggle"}:
        raise SystemExit(f"trigger must be hold or toggle, got {trigger!r}")

    return Settings(
        api_key=api_key,
        api_key_source=source,
        model=str(pick("model", DEFAULT_MODEL)).strip(),
        mode=mode,
        languages=_split(pick("languages", "")),
        vocabulary=_split(pick("vocabulary", "")),
        hotkey=str(pick("hotkey", DEFAULT_HOTKEY)).strip(),
        trigger=trigger,
        beep=_bool(pick("beep", True)),
        overlay=_bool(pick("overlay", True)),
        tray=_bool(pick("tray", True)),
        ui_language=ui_language,
    )


def load_settings(env_file: str | os.PathLike[str] | None = None) -> Settings:
    return resolve(require_key=True, env_file=env_file)
