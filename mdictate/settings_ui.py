"""Settings window (tkinter). Runs as its own process: `mdictate --settings`.

Saving writes settings.json + the OS password store, then tells the running app to reload.
Only values that differ from the fallback (environment / .env / default) are saved, so an
unchanged field keeps following the fallback.
"""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from typing import NamedTuple
from tkinter import messagebox, ttk

from . import __version__, changelog, config
from .hotkey import capture_hotkey
from .i18n import font_for_language, set_language, t

# Every setting the window edits. Each must have an environment-variable fallback in
# config.ENV_NAMES and vice versa (checked by settings_ui_test.py).
FIELDS = ("hotkey", "trigger", "model", "mode", "languages", "vocabulary", "beep", "overlay", "tray", "ui_language")
UI_LANGUAGES = {"auto": None, "ko": "한국어", "en": "English", "zh": "中文"}  # None: translated "automatic"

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


class UpdateView(NamedTuple):
    text: str  # the line next to the button
    button: str  # "Check for updates" or "Update to x.y.z"
    enabled: bool
    version: str  # the version the button installs; "" when it only checks


def update_view(status: str | None, current: str) -> UpdateView:
    """What the update row shows for the app's update status (None: the app is not running).

    The "Update to x.y.z" button appears only once a new version has been downloaded.
    """
    word, _, version = (status or "").partition(" ")
    now = t("update.current", version=current)
    check = t("update.check")
    if status is None:
        return UpdateView(f"{now} · {t('update.app_off')}", check, False, "")
    if word == "ready":
        return UpdateView(t("update.ready", version=version), t("update.apply", version=version), True, version)
    busy = {
        "checking": t("update.checking"),
        "downloading": t("update.downloading", version=version),
        "applying": t("update.applying"),
        "unavailable": f"{now} · {t('update.unavailable')}",
    }
    if word in busy:
        return UpdateView(busy[word], check, False, "")
    done = {"latest": f"{now} · {t('update.latest')}", "failed": t("update.failed")}
    return UpdateView(done.get(word, now), check, True, "")


def _windows_dark_mode() -> bool:
    """True when Windows apps use the dark theme (Settings > Personalization > Colors)."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


class SettingsWindow:
    WIDTH_HINT = 400  # wrap length of the grey hint lines, in pixels

    def __init__(self, send_control) -> None:
        self._send = send_control
        self.current = config.resolve(require_key=False)
        self.fallback = config.resolve(require_key=False, use_saved=False)
        set_language(self.current.ui_language)

        self.root = tk.Tk()
        self.root.title(t("settings.title", version=__version__))
        self.root.resizable(False, False)
        self._apply_theme()

        outer = ttk.Frame(self.root, padding=(22, 16, 22, 18))
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text="mdictate", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text=f"v{__version__}", style="Hint.TLabel").pack(side="left", padx=(8, 0), pady=(8, 0))

        # Two columns: what you change often on the left, set-once things on the right.
        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(6, 0))
        left, right = ttk.Frame(body, width=440), ttk.Frame(body, width=440)
        left.grid(row=0, column=0, sticky="nw", padx=(0, 36))
        right.grid(row=0, column=1, sticky="nw")

        def card(parent, title: str) -> ttk.Frame:
            ttk.Label(parent, text=title, style="Section.TLabel").pack(anchor="w", pady=(14, 6))
            frame = ttk.Frame(parent)
            frame.pack(fill="x")
            frame.columnconfigure(1, weight=1, minsize=250)
            return frame

        def label(frame, row: int, text: str, sticky: str = "w") -> None:
            ttk.Label(frame, text=text).grid(row=row, column=0, sticky=sticky, padx=(0, 18), pady=5)

        def hint(frame, row: int, text: str, column: int = 1) -> None:
            ttk.Label(frame, text=text, style="Hint.TLabel", wraplength=self.WIDTH_HINT, justify="left").grid(
                row=row, column=column, columnspan=3 - column, sticky="w", pady=(0, 4))

        # Dictation ---------------------------------------------------------------------
        c = card(left, t("section.dictation"))
        self.hotkey_var = tk.StringVar(value=self.current.hotkey)
        self.hotkey_text = tk.StringVar(value=_label(self.current.hotkey))
        label(c, 0, t("settings.hotkey"))
        ttk.Label(c, textvariable=self.hotkey_text, style="Strong.TLabel").grid(row=0, column=1, sticky="w")
        self.capture_btn = ttk.Button(c, text=t("settings.change"), command=self.capture)
        self.capture_btn.grid(row=0, column=2, sticky="e")
        self.trigger_var = tk.StringVar(value=self.current.trigger)
        label(c, 1, t("settings.trigger"))
        box = ttk.Frame(c)
        box.grid(row=1, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text=t("settings.toggle"), value="toggle", variable=self.trigger_var).pack(anchor="w")
        ttk.Radiobutton(box, text=t("settings.hold"), value="hold", variable=self.trigger_var).pack(anchor="w")
        self.model_var = tk.StringVar(value=self.current.model)
        label(c, 2, t("settings.model"))
        ttk.Combobox(c, textvariable=self.model_var, values=MODELS).grid(row=2, column=1, columnspan=2, sticky="we")
        hint(c, 3, t("settings.model_hint"))
        self.mode_var = tk.StringVar(value=self.current.mode)
        label(c, 4, t("settings.mode"))
        box = ttk.Frame(c)
        box.grid(row=4, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text=t("settings.smart"), value="smart", variable=self.mode_var).pack(side="left")
        ttk.Radiobutton(box, text=t("settings.verbatim"), value="verbatim", variable=self.mode_var).pack(side="left", padx=(14, 0))

        # Accuracy ----------------------------------------------------------------------
        c = card(left, t("section.accuracy"))
        self.lang_var = tk.StringVar(value=", ".join(self.current.languages))
        label(c, 0, t("settings.languages"))
        ttk.Entry(c, textvariable=self.lang_var).grid(row=0, column=1, columnspan=2, sticky="we")
        hint(c, 1, t("settings.languages_hint"))
        label(c, 2, t("settings.vocabulary"), sticky="nw")
        self.vocab_text = tk.Text(c, height=5, width=30, wrap="word", **self._text_colors)
        self.vocab_text.insert("1.0", "\n".join(self.current.vocabulary))
        self.vocab_text.grid(row=2, column=1, columnspan=2, sticky="we", pady=5)
        hint(c, 3, t("settings.vocabulary_hint"))

        # API key -----------------------------------------------------------------------
        c = card(right, t("section.key"))
        self.key_status = tk.StringVar(value=self._key_status())
        ttk.Label(c, textvariable=self.key_status).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self.key_var = tk.StringVar()
        label(c, 1, t("settings.new_key"))
        ttk.Entry(c, textvariable=self.key_var, show="•").grid(row=1, column=1, sticky="we")
        ttk.Button(c, text=t("settings.check_key"), command=self.check_key).grid(row=1, column=2, sticky="e", padx=(8, 0))
        hint(c, 2, t("settings.new_key_hint"))
        self.delete_btn = ttk.Button(c, text=t("settings.delete_key"), command=self.delete_key)
        if config.get_stored_api_key():  # only when there is something to delete
            self.delete_btn.grid(row=3, column=1, sticky="w", pady=(4, 0))

        # General -----------------------------------------------------------------------
        c = card(right, t("section.general"))
        self._ui_names = {code: name or t("settings.ui_auto") for code, name in UI_LANGUAGES.items()}
        self.ui_language_var = tk.StringVar(value=self._ui_names[self.current.ui_language])
        label(c, 0, t("settings.ui_language"))
        ttk.Combobox(c, textvariable=self.ui_language_var, values=list(self._ui_names.values()),
                     state="readonly", width=24).grid(row=0, column=1, columnspan=2, sticky="w")
        from . import autostart

        self._autostart = autostart
        self.overlay_var = tk.BooleanVar(value=self.current.overlay)
        self.beep_var = tk.BooleanVar(value=self.current.beep)
        self.autostart_var = tk.BooleanVar(value=autostart.is_installed())
        self.tray_var = tk.BooleanVar(value=self.current.tray)
        switches = [
            (self.overlay_var, t("settings.overlay"), None),
            (self.beep_var, t("settings.beep"), None),
            (self.autostart_var, t("settings.autostart"), None),
            (self.tray_var, t("settings.tray"), t("settings.tray_hint")),
        ]
        row = 1
        for var, text, note in switches:
            ttk.Checkbutton(c, text=text, variable=var, style="Switch.TCheckbutton").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=4)
            row += 1
            if note:
                hint(c, row, note, column=0)
                row += 1

        # Updates -----------------------------------------------------------------------
        c = card(right, t("section.update"))
        self.update_text = tk.StringVar(value=t("update.current", version=__version__))
        ttk.Label(c, textvariable=self.update_text, wraplength=self.WIDTH_HINT, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
        self.update_btn = ttk.Button(c, text=t("update.check"), command=self.check_update)
        self.update_btn.grid(row=0, column=2, sticky="e")
        self._update_version = ""
        if changelog.find_file():
            ttk.Button(c, text=t("update.whats_new"), command=self.show_changelog).grid(
                row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

        # Save / Cancel -----------------------------------------------------------------
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(buttons, text=t("settings.cancel"), command=self.root.destroy).pack(side="right")
        ttk.Button(buttons, text=t("settings.save"), style="Accent.TButton", command=self.save).pack(side="right", padx=(0, 8))

        self.root.after(200, self._poll_update)

    def _apply_theme(self) -> None:
        """Windows 11 look (Sun Valley), light or dark like the OS; plain ttk if unavailable."""
        dark = _windows_dark_mode()
        try:
            import sv_ttk

            sv_ttk.set_theme("dark" if dark else "light", self.root)
            chinese = font_for_language("")
            if chinese:  # the theme's Segoe UI fonts lack simplified Chinese glyphs
                from tkinter import font as tkfont

                for name in tkfont.names(self.root):
                    if name.startswith("SunValley"):
                        f = tkfont.nametofont(name, root=self.root)
                        bold = "Semibold" in f.actual("family") or f.cget("weight") == "bold"
                        f.configure(family=chinese, weight="bold" if bold else "normal")
        except Exception:
            pass
        grey, accent = ("#a7a7a7", "#60cdff") if dark else ("#6b6b6b", "#005fb8")  # Windows 11 palette
        base = (font_for_language("Segoe UI"), 10) if sys.platform == "win32" else ("", 10)
        style = ttk.Style(self.root)
        style.configure("Title.TLabel", font=(base[0], 18, "bold"))
        style.configure("Section.TLabel", font=(base[0], 11, "bold"))
        style.configure("Strong.TLabel", font=(base[0], 11, "bold"))
        style.configure("Hint.TLabel", font=(base[0], 9), foreground=grey)
        self._text_colors = (
            {"bg": "#2b2b2b", "fg": "#f3f3f3", "insertbackground": "#f3f3f3", "relief": "flat", "highlightthickness": 1,
             "highlightbackground": "#3d3d3d", "highlightcolor": accent, "font": base}
            if dark else
            {"bg": "#ffffff", "fg": "#1b1b1b", "insertbackground": "#1b1b1b", "relief": "flat", "highlightthickness": 1,
             "highlightbackground": "#d6d6d6", "highlightcolor": accent, "font": base}
        )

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
            self.delete_btn.grid_remove()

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

    # Updates ----------------------------------------------------------------------
    def _poll_update(self) -> None:
        """Ask the running app for its update status once a second while the window is open."""
        self._show_update(self._send("update-status"))
        self.root.after(1000, self._poll_update)

    def _show_update(self, status: str | None) -> None:
        view = update_view(status, __version__)
        self.update_text.set(view.text)
        self._update_version = view.version
        self.update_btn.config(text=view.button, style="Accent.TButton" if view.version else "TButton",
                               state="normal" if view.enabled else "disabled")

    def check_update(self) -> None:
        if self._update_version:
            self._send("update-apply")
            self._show_update("applying")
            self.root.after(2500, self.root.destroy)  # the app restarts into the new version
        else:
            self._send("update-check")
            self._show_update("checking")

    def show_changelog(self) -> None:
        path = changelog.find_file()
        if path is None:
            return
        win = tk.Toplevel(self.root)
        win.title(t("update.whats_new_title"))
        win.geometry("520x460")
        text = tk.Text(win, wrap="word", padx=16, pady=12, **self._text_colors)
        bar = ttk.Scrollbar(win, command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        family = self._text_colors["font"][0]
        text.tag_configure("version", font=(family, 13, "bold"), spacing1=12, spacing3=4)
        text.tag_configure("section", font=(family, 10, "bold"), spacing1=6, spacing3=2)
        text.tag_configure("change", lmargin1=12, lmargin2=24, spacing3=2)
        for kind, line in changelog.entries(path.read_text(encoding="utf-8")):
            text.insert("end", ("• " if kind == "change" else "") + line + "\n", kind)
        text.configure(state="disabled")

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
