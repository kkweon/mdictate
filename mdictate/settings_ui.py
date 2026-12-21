"""Settings window (tkinter). Runs as its own process: `mdictate --settings`.

Saving writes settings.json + the OS password store, then tells the running app to reload.
Only values that differ from the fallback (environment / .env / default) are saved, so an
unchanged field keeps following the fallback.
"""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import __version__, config
from .i18n import set_language, t

# Every setting the window edits. Each must have an environment-variable fallback in
# config.ENV_NAMES and vice versa (checked by settings_ui_test.py).
FIELDS = ("hotkey", "trigger", "model", "mode", "languages", "vocabulary", "beep", "overlay", "tray", "ui_language")
UI_LANGUAGES = {"auto": None, "ko": "한국어", "en": "English"}  # None: translated "automatic"
from .hotkey import capture_hotkey

MODELS = ["gemini-transcribe-1", "gemini-transcribe-live-1", "gemini-3.5-flash-lite"]
SETTINGS_PORT = 47822  # localhost: only one settings window at a time


def ask_open_window_to_focus() -> bool:
    """If a settings window is already open, bring it to the front and return True."""
    import socket

    if sys.platform == "win32":
        try:  # let the open window take the foreground (we hold it: the user just clicked)
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except Exception:
            pass
    try:
        with socket.create_connection(("127.0.0.1", SETTINGS_PORT), timeout=1) as conn:
            conn.sendall(b"focus")
            conn.recv(16)
        return True
    except OSError:
        return False


def _claim_single_window():
    """Bind the settings port; None if another settings window holds it."""
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", SETTINGS_PORT))
    except OSError:
        sock.close()
        return None
    sock.listen()
    return sock


def _label(spec: str) -> str:
    from .app import hotkey_label

    return hotkey_label(spec) if spec else ""


def _mask(key: str) -> str:
    return f"…{key[-4:]}" if len(key) >= 4 else t("settings.short_value")


class SettingsWindow:
    def __init__(self, send_control) -> None:
        self._send = send_control
        self.current = config.resolve(require_key=False)
        self.fallback = config.resolve(require_key=False, use_saved=False)
        set_language(self.current.ui_language)

        self.root = tk.Tk()
        self.root.title(t("settings.title", version=__version__))
        self.root.resizable(False, False)
        frm = ttk.Frame(self.root, padding=16)
        frm.grid()
        row = 0

        def section(text: str) -> None:
            nonlocal row
            ttk.Label(frm, text=text, font=("", 10, "bold")).grid(row=row, column=0, columnspan=3, sticky="w", pady=(10, 2))
            row += 1

        def hint(text: str) -> None:
            nonlocal row
            ttk.Label(frm, text=text, foreground="#666").grid(row=row, column=1, columnspan=2, sticky="w")
            row += 1

        # API key ------------------------------------------------------------------
        section(t("settings.key_section"))
        self.key_var = tk.StringVar()
        ttk.Label(frm, text=t("settings.new_key")).grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.key_var, show="•", width=44).grid(row=row, column=1, sticky="we")
        ttk.Button(frm, text=t("settings.check_key"), command=self.check_key).grid(row=row, column=2, padx=(6, 0))
        row += 1
        self.key_status = tk.StringVar(value=self._key_status())
        ttk.Label(frm, textvariable=self.key_status, foreground="#666").grid(row=row, column=1, sticky="w")
        ttk.Button(frm, text=t("settings.delete_key"), command=self.delete_key).grid(row=row, column=2, padx=(6, 0))
        row += 1
        hint(t("settings.key_hint"))

        # Hotkey -------------------------------------------------------------------
        section(t("settings.hotkey_section"))
        self.hotkey_var = tk.StringVar(value=self.current.hotkey)
        self.hotkey_text = tk.StringVar(value=_label(self.current.hotkey))
        ttk.Label(frm, text=t("settings.hotkey")).grid(row=row, column=0, sticky="w")
        ttk.Label(frm, textvariable=self.hotkey_text, font=("", 11, "bold")).grid(row=row, column=1, sticky="w")
        self.capture_btn = ttk.Button(frm, text=t("settings.capture"), command=self.capture)
        self.capture_btn.grid(row=row, column=2, padx=(6, 0))
        row += 1
        hint(t("settings.default", value=_label(self.fallback.hotkey)))
        self.trigger_var = tk.StringVar(value=self.current.trigger)
        ttk.Label(frm, text=t("settings.trigger")).grid(row=row, column=0, sticky="w")
        box = ttk.Frame(frm)
        box.grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text=t("settings.toggle"), value="toggle", variable=self.trigger_var).pack(side="left")
        ttk.Radiobutton(box, text=t("settings.hold"), value="hold", variable=self.trigger_var).pack(side="left", padx=8)
        row += 1

        # Transcription ------------------------------------------------------------
        section(t("settings.dictation_section"))
        self.model_var = tk.StringVar(value=self.current.model)
        ttk.Label(frm, text=t("settings.model")).grid(row=row, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=self.model_var, values=MODELS, width=42).grid(row=row, column=1, sticky="we")
        row += 1
        hint(t("settings.model_hint"))
        self.mode_var = tk.StringVar(value=self.current.mode)
        ttk.Label(frm, text=t("settings.mode")).grid(row=row, column=0, sticky="w")
        box = ttk.Frame(frm)
        box.grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text=t("settings.smart"), value="smart", variable=self.mode_var).pack(side="left")
        ttk.Radiobutton(box, text=t("settings.verbatim"), value="verbatim", variable=self.mode_var).pack(side="left", padx=8)
        row += 1
        self.lang_var = tk.StringVar(value=", ".join(self.current.languages))
        ttk.Label(frm, text=t("settings.languages")).grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.lang_var, width=44).grid(row=row, column=1, sticky="we")
        row += 1
        hint(t("settings.languages_hint"))
        ttk.Label(frm, text=t("settings.vocabulary")).grid(row=row, column=0, sticky="nw")
        self.vocab_text = tk.Text(frm, width=44, height=4)
        self.vocab_text.insert("1.0", "\n".join(self.current.vocabulary))
        self.vocab_text.grid(row=row, column=1, sticky="we")
        row += 1
        hint(t("settings.vocabulary_hint"))

        # Behaviour ------------------------------------------------------------------
        section(t("settings.other_section"))
        self.beep_var = tk.BooleanVar(value=self.current.beep)
        ttk.Checkbutton(frm, text=t("settings.beep"), variable=self.beep_var).grid(row=row, column=1, sticky="w")
        row += 1
        self.overlay_var = tk.BooleanVar(value=self.current.overlay)
        ttk.Checkbutton(frm, text=t("settings.overlay"), variable=self.overlay_var).grid(row=row, column=1, sticky="w")
        row += 1
        from . import autostart

        self._autostart = autostart
        self.autostart_var = tk.BooleanVar(value=autostart.is_installed())
        ttk.Checkbutton(frm, text=t("settings.autostart"), variable=self.autostart_var).grid(row=row, column=1, sticky="w")
        row += 1
        self.tray_var = tk.BooleanVar(value=self.current.tray)
        ttk.Checkbutton(frm, text=t("settings.tray"), variable=self.tray_var).grid(row=row, column=1, sticky="w")
        row += 1
        hint(t("settings.tray_hint"))
        self._ui_names = {code: name or t("settings.ui_auto") for code, name in UI_LANGUAGES.items()}
        self.ui_language_var = tk.StringVar(value=self._ui_names[self.current.ui_language])
        ttk.Label(frm, text=t("settings.ui_language")).grid(row=row, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=self.ui_language_var, values=list(self._ui_names.values()),
                     state="readonly", width=24).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(frm, text=t("settings.version", version=__version__), foreground="#999").grid(row=row, column=0, columnspan=3, sticky="w", pady=(10, 0))
        row += 1
        ttk.Label(frm, text=t("settings.file", path=config.settings_file()), foreground="#999").grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1

        buttons = ttk.Frame(frm)
        buttons.grid(row=row, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text=t("settings.cancel"), command=self.root.destroy).pack(side="right")
        ttk.Button(buttons, text=t("settings.save"), command=self.save).pack(side="right", padx=6)

    # Actions --------------------------------------------------------------------
    def _key_status(self) -> str:
        stored = config.get_stored_api_key()
        if stored:
            return t("settings.key_from_settings", masked=_mask(stored))
        if self.fallback.api_key:
            return t("settings.key_from_env", masked=_mask(self.fallback.api_key))
        return t("settings.no_key")

    def capture(self) -> None:
        self.capture_btn.config(state="disabled")
        self.hotkey_text.set(t("settings.press_keys"))
        self._send("pause")  # the running app releases its hotkey meanwhile

        def worker():
            spec = capture_hotkey(timeout=15)
            self._send("resume")
            self.root.after(0, lambda: self._captured(spec))

        threading.Thread(target=worker, daemon=True).start()

    def _captured(self, spec: str | None) -> None:
        self.capture_btn.config(state="normal")
        if spec and "+" not in spec and not spec.startswith("<f"):
            messagebox.showwarning(t("settings.hotkey"), t("settings.letter_only"))
            spec = None
        if spec:
            self.hotkey_var.set(spec)
        self.hotkey_text.set(_label(self.hotkey_var.get()))

    def check_key(self) -> None:
        key = self.key_var.get().strip() or self.current.api_key
        model = self.model_var.get().strip()
        if not key:
            messagebox.showerror(t("settings.check_key"), t("settings.no_key_to_check"))
            return
        try:
            from google import genai

            client = genai.Client(api_key=key, http_options={"api_version": "v1beta", "timeout": 15_000})
            client.models.get(model=model)
            messagebox.showinfo(t("settings.check_key"), t("settings.key_ok", model=model))
        except Exception as exc:
            messagebox.showerror(t("settings.check_key"), t("settings.failed", error=exc))

    def delete_key(self) -> None:
        if not config.get_stored_api_key():
            messagebox.showinfo(t("settings.delete_key"), t("settings.nothing_saved"))
            return
        if messagebox.askyesno(t("settings.delete_key"), t("settings.confirm_delete")):
            config.delete_stored_api_key()
            self.key_status.set(self._key_status())

    def save(self) -> None:
        fb = self.fallback
        vocab = [v.strip() for v in self.vocab_text.get("1.0", "end").replace(",", "\n").splitlines() if v.strip()]
        langs = [v.strip() for v in self.lang_var.get().split(",") if v.strip()]
        chosen = {
            "hotkey": self.hotkey_var.get().strip(),
            "trigger": self.trigger_var.get(),
            "model": self.model_var.get().strip(),
            "mode": self.mode_var.get(),
            "languages": langs,
            "vocabulary": vocab,
            "beep": self.beep_var.get(),
            "overlay": self.overlay_var.get(),
            "tray": self.tray_var.get(),
            "ui_language": next(code for code, name in self._ui_names.items() if name == self.ui_language_var.get()),
        }
        defaults = {name: getattr(fb, name) for name in FIELDS}
        # Keep only what differs from the fallback (environment variables / defaults).
        to_save = {name: chosen[name] for name in FIELDS if chosen[name] != defaults[name]}
        for flag in ("beep", "overlay", "tray"):
            if flag in to_save:
                to_save[flag] = "1" if to_save[flag] else "0"
        try:
            from .hotkey import parse_hotkey

            parse_hotkey(chosen["hotkey"])
        except BaseException:
            messagebox.showerror(t("settings.hotkey"), t("settings.bad_hotkey", hotkey=chosen["hotkey"]))
            return

        config.write_user_settings(to_save)
        new_key = self.key_var.get().strip()
        if new_key:
            config.set_stored_api_key(new_key)

        want_auto = self.autostart_var.get()
        if want_auto != self._autostart.is_installed():
            if want_auto:
                self._autostart.install(start_now=False)
            else:
                self._autostart.uninstall()

        running = self._send("reload")
        note = t("settings.applied_now") if running else t("settings.applied_later")
        messagebox.showinfo(t("settings.save"), t("settings.saved", note=note))
        self.root.destroy()

    def bring_to_front(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(200, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def serve_focus_requests(self, sock) -> None:
        def loop():
            while True:
                try:
                    conn, _ = sock.accept()
                except OSError:
                    return
                with conn:
                    if conn.recv(16) == b"focus":
                        conn.sendall(b"ok")
                        self.root.after(0, self.bring_to_front)

        threading.Thread(target=loop, daemon=True).start()

    def run(self) -> None:
        self.root.after(0, self.bring_to_front)
        self.root.mainloop()


def main(send_control) -> None:
    sock = _claim_single_window()
    if sock is None:
        ask_open_window_to_focus()
        return
    if sys.platform == "win32":
        try:  # crisp text on high-DPI screens
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    window = SettingsWindow(send_control)
    window.serve_focus_requests(sock)
    try:
        window.run()
    finally:
        sock.close()
