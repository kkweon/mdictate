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

from . import config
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
    return f"…{key[-4:]}" if len(key) >= 4 else "(짧은 값)"


class SettingsWindow:
    def __init__(self, send_control) -> None:
        self._send = send_control
        self.current = config.resolve(require_key=False)
        self.fallback = config.resolve(require_key=False, use_saved=False)

        self.root = tk.Tk()
        self.root.title("mdictate 설정")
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
        section("Gemini API 키")
        self.key_var = tk.StringVar()
        ttk.Label(frm, text="새 키").grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.key_var, show="•", width=44).grid(row=row, column=1, sticky="we")
        ttk.Button(frm, text="키 확인", command=self.check_key).grid(row=row, column=2, padx=(6, 0))
        row += 1
        self.key_status = tk.StringVar(value=self._key_status())
        ttk.Label(frm, textvariable=self.key_status, foreground="#666").grid(row=row, column=1, sticky="w")
        ttk.Button(frm, text="저장된 키 삭제", command=self.delete_key).grid(row=row, column=2, padx=(6, 0))
        row += 1
        hint("키는 운영체제 비밀번호 저장소에 저장됩니다. 비워 두면 기존 키를 그대로 씁니다.")

        # Hotkey -------------------------------------------------------------------
        section("단축키")
        self.hotkey_var = tk.StringVar(value=self.current.hotkey)
        self.hotkey_text = tk.StringVar(value=_label(self.current.hotkey))
        ttk.Label(frm, text="단축키").grid(row=row, column=0, sticky="w")
        ttk.Label(frm, textvariable=self.hotkey_text, font=("", 11, "bold")).grid(row=row, column=1, sticky="w")
        self.capture_btn = ttk.Button(frm, text="새 단축키 입력", command=self.capture)
        self.capture_btn.grid(row=row, column=2, padx=(6, 0))
        row += 1
        hint(f"기본값: {_label(self.fallback.hotkey)}")
        self.trigger_var = tk.StringVar(value=self.current.trigger)
        ttk.Label(frm, text="누르는 방식").grid(row=row, column=0, sticky="w")
        box = ttk.Frame(frm)
        box.grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text="한 번 눌러 시작, 다시 눌러 끝", value="toggle", variable=self.trigger_var).pack(side="left")
        ttk.Radiobutton(box, text="누르는 동안 녹음", value="hold", variable=self.trigger_var).pack(side="left", padx=8)
        row += 1

        # Transcription ------------------------------------------------------------
        section("받아쓰기")
        self.model_var = tk.StringVar(value=self.current.model)
        ttk.Label(frm, text="모델").grid(row=row, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=self.model_var, values=MODELS, width=42).grid(row=row, column=1, sticky="we")
        row += 1
        hint("transcribe-1: 저렴 · live-1: 빠름(약 2배 가격) · 다른 모델 이름도 입력 가능")
        self.mode_var = tk.StringVar(value=self.current.mode)
        ttk.Label(frm, text="정리 방식").grid(row=row, column=0, sticky="w")
        box = ttk.Frame(frm)
        box.grid(row=row, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(box, text="깔끔하게 (군말 제거)", value="smart", variable=self.mode_var).pack(side="left")
        ttk.Radiobutton(box, text="들은 그대로", value="verbatim", variable=self.mode_var).pack(side="left", padx=8)
        row += 1
        self.lang_var = tk.StringVar(value=", ".join(self.current.languages))
        ttk.Label(frm, text="언어").grid(row=row, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.lang_var, width=44).grid(row=row, column=1, sticky="we")
        row += 1
        hint("비우면 자동 감지 (한국어·영어 섞어 말해도 됨). 예: ko-KR, en-US")
        ttk.Label(frm, text="용어").grid(row=row, column=0, sticky="nw")
        self.vocab_text = tk.Text(frm, width=44, height=4)
        self.vocab_text.insert("1.0", "\n".join(self.current.vocabulary))
        self.vocab_text.grid(row=row, column=1, sticky="we")
        row += 1
        hint("정확히 받아써야 할 이름·영어 용어, 한 줄에 하나 (예: GitHub)")

        # Behaviour ------------------------------------------------------------------
        section("기타")
        self.beep_var = tk.BooleanVar(value=self.current.beep)
        ttk.Checkbutton(frm, text="녹음 시작·끝 알림음", variable=self.beep_var).grid(row=row, column=1, sticky="w")
        row += 1
        self.overlay_var = tk.BooleanVar(value=self.current.overlay)
        ttk.Checkbutton(frm, text="마우스 커서 옆에 상태 표시 (듣는 중 / 받아쓰는 중)", variable=self.overlay_var).grid(row=row, column=1, sticky="w")
        row += 1
        from . import autostart

        self._autostart = autostart
        self.autostart_var = tk.BooleanVar(value=autostart.is_installed())
        ttk.Checkbutton(frm, text="로그인할 때 자동 실행", variable=self.autostart_var).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(frm, text=f"설정 파일: {config.settings_file()}", foreground="#999").grid(row=row, column=0, columnspan=3, sticky="w", pady=(10, 0))
        row += 1

        buttons = ttk.Frame(frm)
        buttons.grid(row=row, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="취소", command=self.root.destroy).pack(side="right")
        ttk.Button(buttons, text="저장", command=self.save).pack(side="right", padx=6)

    # Actions --------------------------------------------------------------------
    def _key_status(self) -> str:
        stored = config.get_stored_api_key()
        if stored:
            return f"사용 중: 설정 창에 저장한 키 ({_mask(stored)})"
        if self.fallback.api_key:
            return f"사용 중: 환경변수 MDICTATE_API_KEY 또는 GEMINI_API_KEY ({_mask(self.fallback.api_key)})"
        return "키 없음: 받아쓰기가 동작하지 않습니다"

    def capture(self) -> None:
        self.capture_btn.config(state="disabled")
        self.hotkey_text.set("지금 원하는 키 조합을 누르세요…")
        self._send("pause")  # the running app releases its hotkey meanwhile

        def worker():
            spec = capture_hotkey(timeout=15)
            self._send("resume")
            self.root.after(0, lambda: self._captured(spec))

        threading.Thread(target=worker, daemon=True).start()

    def _captured(self, spec: str | None) -> None:
        self.capture_btn.config(state="normal")
        if spec and "+" not in spec and not spec.startswith("<f"):
            messagebox.showwarning("단축키", "글자 키 하나만으로는 쓸 수 없습니다. Ctrl·Alt·Win 같은 키와 함께 눌러 주세요.")
            spec = None
        if spec:
            self.hotkey_var.set(spec)
        self.hotkey_text.set(_label(self.hotkey_var.get()))

    def check_key(self) -> None:
        key = self.key_var.get().strip() or self.current.api_key
        model = self.model_var.get().strip()
        if not key:
            messagebox.showerror("키 확인", "확인할 키가 없습니다.")
            return
        try:
            from google import genai

            client = genai.Client(api_key=key, http_options={"api_version": "v1beta", "timeout": 15_000})
            client.models.get(model=model)
            messagebox.showinfo("키 확인", f"키가 유효하고, 모델 {model} 을(를) 쓸 수 있습니다.")
        except Exception as exc:
            messagebox.showerror("키 확인", f"실패: {exc}")

    def delete_key(self) -> None:
        if not config.get_stored_api_key():
            messagebox.showinfo("저장된 키 삭제", "설정 창에 저장된 키가 없습니다.")
            return
        if messagebox.askyesno("저장된 키 삭제", "설정 창에 저장한 키를 지웁니다. 환경변수 키가 있으면 그걸 씁니다. 지울까요?"):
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
        }
        defaults = {
            "hotkey": fb.hotkey, "trigger": fb.trigger, "model": fb.model, "mode": fb.mode,
            "languages": fb.languages, "vocabulary": fb.vocabulary, "beep": fb.beep,
            "overlay": fb.overlay,
        }
        # Keep only what differs from the fallback; booleans that equal the fallback are dropped too.
        to_save = {k: v for k, v in chosen.items() if v != defaults[k]}
        for flag in ("beep", "overlay"):
            if flag in to_save:
                to_save[flag] = "1" if to_save[flag] else "0"
        try:
            from .hotkey import parse_hotkey

            parse_hotkey(chosen["hotkey"])
        except BaseException:
            messagebox.showerror("단축키", f"단축키 형식이 잘못됐습니다: {chosen['hotkey']}")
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
        note = "실행 중인 앱에 바로 적용했습니다." if running else "앱이 꺼져 있습니다. 다음에 켤 때 적용됩니다."
        messagebox.showinfo("저장", f"저장했습니다. {note}")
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
