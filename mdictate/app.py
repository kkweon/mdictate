"""Entry point: `mdictate` (or `python -m mdictate`)."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

from . import __version__
from .i18n import set_language, t
from .audio import Recorder, beep, duration_seconds, is_silent, wav_to_pcm16k
from .config import resolve
from .hotkey import HotkeyListener
from .output import type_text
from .transcriber import LiveTranscriber, make_transcriber

MIN_SECONDS = 0.3
MAX_SECONDS = 300  # a stuck recording stops by itself after 5 minutes
CONTROL_PORT = 47821  # localhost only: one running copy, and `--stop` / `--status`

_log_file = None


def log_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Logs"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return base / "mdictate" / "mdictate.log"


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    if _log_file is not None:
        _log_file.write(line + "\n")
        _log_file.flush()
    elif sys.stdout is not None:
        print(line, flush=True)


def _open_log_if_windowless() -> None:
    """pythonw / launchd / systemd runs have no console: write the log to a file instead."""
    global _log_file
    if sys.stdout is None or not sys.stdout.isatty():
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > 1_000_000:
            path.replace(path.with_suffix(".log.old"))
        _log_file = open(path, "a", encoding="utf-8")


# Single instance + control -------------------------------------------------------
def _send_control(command: str) -> str | None:
    try:
        with socket.create_connection(("127.0.0.1", CONTROL_PORT), timeout=2) as conn:
            conn.sendall(command.encode())
            return conn.recv(1024).decode()
    except OSError:
        return None


# Commands the settings window sends: apply settings, release the hotkey while it records a new
# one, and the update row (status / check now / apply now).
COMMANDS = ("reload", "pause", "resume", "update-status", "update-check", "update-apply")


class ControlServer:
    def __init__(self, on_stop, on_command=None) -> None:
        self._on_stop = on_stop
        self._on_command = on_command  # returns the reply text (or None for "ok")
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform == "win32":
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self._sock.bind(("127.0.0.1", CONTROL_PORT))  # raises OSError if another copy runs
        self._sock.listen()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            conn, _ = self._sock.accept()
            with conn:
                command = conn.recv(64).decode().strip()
                if command == "stop":
                    conn.sendall(b"stopping")
                    self._on_stop()
                elif command in COMMANDS and self._on_command:
                    reply = self._on_command(command)
                    conn.sendall((reply or "ok").encode())
                else:
                    conn.sendall(f"running pid {os.getpid()}".encode())


# Dictation -------------------------------------------------------------------------
class Dictation:
    def __init__(self, settings) -> None:
        self.hotkey: HotkeyListener | None = None
        self.tray = None
        self._busy = threading.Lock()
        self._recording = False
        self._timer: threading.Timer | None = None
        self._done = threading.Event()
        self.updater = None
        self.overlay = None
        self._build(settings)

    def _build(self, settings) -> None:
        """(Re)create the parts that depend on settings: transcriber and recorder."""
        self.settings = settings
        set_language(settings.ui_language)
        self.transcriber = make_transcriber(settings) if settings.api_key else None
        live = isinstance(self.transcriber, LiveTranscriber)
        self.recorder = Recorder(on_chunk=self.transcriber.feed if live else None)

    def _summary(self) -> str:
        s = self.settings
        return t(f"summary.{s.trigger}", hotkey=hotkey_label(s.hotkey), model=s.model)

    def _idle_state(self) -> str:
        return "idle" if self.transcriber else "setup"

    def _state(self, state: str) -> None:
        if self.overlay is not None:
            self.overlay.set_state(state if self.settings.overlay else "idle")
        if self.tray is not None:
            try:
                self.tray.set_state(state)
            except Exception:
                pass

    # Control commands from the settings window ---------------------------------------
    def on_command(self, command: str) -> str | None:
        if command == "pause" and self.hotkey:
            self.hotkey.pause()
        elif command == "resume" and self.hotkey:
            self.hotkey.resume()
        elif command == "reload":
            threading.Thread(target=self.reload, daemon=True).start()
        elif command == "update-status":
            return self.updater.status if self.updater else "unavailable"
        elif command == "update-check" and self.updater:
            self.updater.request_check()
        elif command == "update-apply":
            threading.Thread(target=self._apply_update, daemon=True).start()
        return None

    def reload(self) -> None:
        try:
            new = resolve(require_key=False)
        except SystemExit as exc:
            log(f"settings not applied: {exc}")
            return
        # Wait for any recording / transcription in progress to finish first.
        if not self._busy.acquire(timeout=MAX_SECONDS + 70):
            log("settings not applied: still busy")
            return
        try:
            old, old_transcriber = self.settings, self.transcriber
            self._build(new)
            if hasattr(old_transcriber, "close"):
                old_transcriber.close()
            if (new.hotkey, new.trigger) != (old.hotkey, old.trigger) and self.hotkey:
                self.hotkey.stop()
                self.hotkey = HotkeyListener(new.hotkey, new.trigger, self.on_start, self.on_stop)
                self.hotkey.start()
            if self.tray is not None:
                self.tray.set_summary(self._summary())
            self._state(self._idle_state())
            log(f"settings applied: {new.hotkey} ({new.trigger}), model {new.model}, mode {new.mode}, key from {new.api_key_source or 'nowhere'}")
        except Exception as exc:
            log(f"settings not applied: {exc!r}")
        finally:
            self._busy.release()

    def on_start(self) -> None:
        if self._recording:
            return
        if self.transcriber is None:
            log("no API key yet; opening settings")
            open_settings()
            return
        if not self._busy.acquire(blocking=False):
            log("still transcribing the last clip; ignored")
            return
        self._recording = True
        try:
            if isinstance(self.transcriber, LiveTranscriber):
                self.transcriber.start()
            self.recorder.start()
        except Exception as exc:
            self._recording = False
            self._busy.release()
            log(f"could not start recording: {exc}")
            return
        self._timer = threading.Timer(MAX_SECONDS, self._auto_stop)
        self._timer.daemon = True
        self._timer.start()
        self._state("recording")
        if self.settings.beep:
            beep(880)
        log("recording...")

    def _auto_stop(self) -> None:
        log(f"recording hit the {MAX_SECONDS}s limit; stopping")
        if self.hotkey:
            self.hotkey.reset()
        self.on_stop()

    def on_stop(self) -> None:
        if not self._recording:
            return
        self._recording = False
        if self._timer:
            self._timer.cancel()
        pcm = self.recorder.stop()
        self._state("transcribing")
        if self.settings.beep:
            beep(660)
        threading.Thread(target=self._finish, args=(pcm,), daemon=True).start()

    def _finish(self, pcm: bytes) -> None:
        try:
            seconds = duration_seconds(pcm)
            live = isinstance(self.transcriber, LiveTranscriber)
            if seconds < MIN_SECONDS or is_silent(pcm):
                log(f"no speech ({seconds:.1f}s); skipped")
                if live:
                    self.transcriber.finish()
                return
            t0 = time.monotonic()
            text = self.transcriber.finish() if live else self.transcriber.transcribe(pcm)
            log(f"{seconds:.1f}s audio -> {time.monotonic() - t0:.1f}s wait: {text!r}")
            type_text(text, self.hotkey.modifiers_down if self.hotkey else None)
        except Exception as exc:
            log(f"transcription failed: {exc}")
        finally:
            self._state(self._idle_state())
            self._busy.release()

    def _update_ready(self, version: str) -> None:
        if self.tray is not None:
            self.tray.set_update_ready(version)

    def _apply_update(self) -> None:
        if self._recording or self._busy.locked():
            log("busy; update not applied now")
            return
        log("applying update and restarting")
        self.updater.apply_and_restart()  # Velopack waits for this process to exit, then restarts it
        self.stop_all()

    def stop_all(self) -> None:
        """Shut down; if anything hangs (audio driver, network), force the process out after 5 s."""
        threading.Thread(target=_force_exit_after, args=(5.0,), daemon=True).start()
        self._done.set()
        if self.updater is not None:
            self.updater.stop()
        if self._recording:
            self._recording = False
            try:
                self.recorder.stop()
            except Exception:
                pass
        if self.hotkey:
            self.hotkey.stop()
        if self.overlay is not None:
            self.overlay.stop()
        if self.tray is not None:
            self.tray.stop()

    def run(self) -> None:
        s = self.settings
        self.hotkey = HotkeyListener(s.hotkey, s.trigger, self.on_start, self.on_stop)
        try:
            ControlServer(on_stop=self.stop_all, on_command=self.on_command)
        except OSError:
            log("another copy is already running; opening its settings instead")
            open_settings()
            return
        self.hotkey.start()
        from .overlay import Overlay

        self.overlay = Overlay(level=lambda: self.recorder.level, log=log)
        self.overlay.start()
        how = "hold" if s.trigger == "hold" else "press to start/stop"
        log(f"mdictate {__version__} ready: {s.hotkey} ({how}), model {s.model}, mode {s.mode}, "
            f"key from {s.api_key_source or 'nowhere'}")
        if not s.api_key:
            log("no Gemini API key; opening settings")
            open_settings()

        if s.tray:
            try:
                from .tray import Tray

                self.tray = Tray(self._summary(), log_path(), self.stop_all, open_settings, self._idle_state())
            except Exception as exc:
                log(f"tray icon unavailable: {exc}")
                self.tray = None

        from .updater import Updater

        self.updater = Updater(log, self._update_ready)
        if self.tray is not None:
            self.tray.on_update = self._apply_update
        self.updater.start()
        try:
            if self.tray is not None:
                self.tray.run()  # blocks until Quit / --stop (must own the main thread on macOS)
            else:
                self._done.wait()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop_all()
            log("stopped")


def open_settings() -> None:
    """Open the settings window in its own process (tkinter must own its own main thread).

    Only one window at a time: if one is open, bring it to the front instead.
    """
    from .settings_ui import ask_open_window_to_focus

    if ask_open_window_to_focus():
        return
    if getattr(sys, "frozen", False):  # packaged build: the exe itself takes --settings
        cmd, cwd = [sys.executable, "--settings"], None
    else:
        cmd, cwd = [sys.executable, "-m", "mdictate", "--settings"], Path(__file__).resolve().parents[1]
    import subprocess

    subprocess.Popen(cmd, cwd=cwd)


def _force_exit_after(seconds: float) -> None:
    time.sleep(seconds)
    log("shutdown took too long; forcing exit")
    os._exit(0)


def hotkey_label(spec: str) -> str:
    """'<cmd>+h' -> 'Win+H' (Windows) / 'Cmd+H' (macOS)."""
    names = {"cmd": "Win" if sys.platform == "win32" else ("Cmd" if sys.platform == "darwin" else "Super"),
             "ctrl": "Ctrl", "alt": "Option" if sys.platform == "darwin" else "Alt", "shift": "Shift"}
    parts = []
    for part in spec.split("+"):
        key = part.strip().strip("<>")
        parts.append(names.get(key, key.capitalize() if len(key) > 1 else key.upper()))
    return "+".join(parts)


def transcribe_file(settings, path: Path) -> None:
    """Test path: transcribe a WAV file and print the text (no hotkey, no paste)."""
    pcm = wav_to_pcm16k(path.read_bytes())
    transcriber = make_transcriber(settings)
    t0 = time.monotonic()
    if isinstance(transcriber, LiveTranscriber):
        transcriber.start()
        for i in range(0, len(pcm), 3200):  # 100 ms chunks, streamed in real time
            transcriber.feed(pcm[i : i + 3200])
            time.sleep(0.1)
        t_end = time.monotonic()
        text = transcriber.finish()
        wait = time.monotonic() - t_end
    else:
        text = transcriber.transcribe(pcm)
        wait = time.monotonic() - t0
    print(f"model={settings.model} mode={settings.mode} audio={duration_seconds(pcm):.1f}s wait_after_end={wait:.1f}s")
    print(text)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Push-to-talk dictation with the Gemini API")
    parser.add_argument("--env-file", help="path to a .env file (default: ./.env)")
    parser.add_argument("--model", help="override MDICTATE_MODEL")
    parser.add_argument("--mode", choices=["smart", "verbatim"], help="override MDICTATE_MODE")
    parser.add_argument("--file", type=Path, help="transcribe a WAV file and print the result, then exit")
    parser.add_argument("--install-autostart", action="store_true", help="start at login (and start now)")
    parser.add_argument("--uninstall-autostart", action="store_true", help="stop starting at login")
    parser.add_argument("--stop", action="store_true", help="stop the running copy")
    parser.add_argument("--status", action="store_true", help="show whether a copy is running")
    parser.add_argument("--settings", action="store_true", help="open the settings window")
    args = parser.parse_args(argv)

    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.status:
        print(_send_control("status") or "not running")
        print(f"log: {log_path()}")
        return
    if args.stop:
        print(_send_control("stop") or "not running")
        return
    if args.settings:
        from .settings_ui import main as settings_main

        settings_main(_send_control)
        return
    if args.install_autostart or args.uninstall_autostart:
        from . import autostart

        if args.uninstall_autostart:
            _send_control("stop")
            print(f"removed start-at-login: {autostart.uninstall()}")
        else:
            if _send_control("status"):
                _send_control("stop")
                time.sleep(1)
            print(f"registered start-at-login: {autostart.install()}")
            print(f"log: {log_path()}")
        return

    if not args.file:
        _open_log_if_windowless()
    try:
        # The background app may start without a key (it then opens the settings window);
        # the one-shot --file test needs one.
        settings = resolve(require_key=bool(args.file), env_file=args.env_file)
    except SystemExit as exc:
        log(f"cannot start: {exc}")
        raise
    if args.model:
        settings.model = args.model
    if args.mode:
        settings.mode = args.mode

    if args.file:
        transcribe_file(settings, args.file)
        return
    try:
        Dictation(settings).run()
    except Exception as exc:
        log(f"crashed: {exc!r}")
        raise


if __name__ == "__main__":
    main()
