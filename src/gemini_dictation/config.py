"""Settings from environment variables and an optional .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .hotkey import DEFAULT_HOTKEY

DEFAULT_MODEL = "gemini-transcribe-1"


def _split(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


@dataclass
class Settings:
    api_key: str
    model: str = DEFAULT_MODEL
    mode: str = "smart"
    languages: list[str] = field(default_factory=list)
    vocabulary: list[str] = field(default_factory=list)
    hotkey: str = DEFAULT_HOTKEY
    trigger: str = "hold"
    beep: bool = True
    tray: bool = True

    @property
    def backend_kind(self) -> str:
        """Which API path a model needs: live streaming, transcribe, or generic prompt."""
        name = self.model.lower()
        if "live" in name:
            return "live"
        if "transcribe" in name:
            return "transcribe"
        return "generic"


def load_settings(env_file: str | os.PathLike[str] | None = None) -> Settings:
    # Real environment variables win over .env (override=False).
    candidates = [Path(env_file)] if env_file else [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)
            break

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not api_key:
        raise SystemExit(
            "GEMINI_API_KEY is not set. Put it in your environment or in a .env file (see .env.example)."
        )

    mode = (os.environ.get("DICTATION_MODE") or "smart").strip().lower()
    if mode not in {"smart", "verbatim"}:
        raise SystemExit(f"DICTATION_MODE must be smart or verbatim, got {mode!r}")
    trigger = (os.environ.get("DICTATION_TRIGGER") or "hold").strip().lower()
    if trigger not in {"hold", "toggle"}:
        raise SystemExit(f"DICTATION_TRIGGER must be hold or toggle, got {trigger!r}")

    return Settings(
        api_key=api_key,
        model=(os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL).strip(),
        mode=mode,
        languages=_split(os.environ.get("DICTATION_LANGUAGES")),
        vocabulary=_split(os.environ.get("DICTATION_VOCABULARY")),
        hotkey=(os.environ.get("DICTATION_HOTKEY") or DEFAULT_HOTKEY).strip(),
        trigger=trigger,
        beep=(os.environ.get("DICTATION_BEEP") or "1").strip() not in {"0", "false", "no", "off"},
        tray=(os.environ.get("DICTATION_TRAY") or "1").strip() not in {"0", "false", "no", "off"},
    )
