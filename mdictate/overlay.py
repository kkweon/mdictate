"""A small badge next to the mouse cursor that shows what dictation is doing.

- recording:    red dot, "Listening" / "듣는 중", and a live microphone level bar
- transcribing: amber spinner, "Transcribing" / "받아쓰는 중"
- idle:         hidden

The badge never takes keyboard focus and lets clicks pass through, so typing keeps going
to the app the user is in. It follows the mouse cursor rather than the text caret, because
many apps (Chrome, Electron) do not report their caret position to Windows.

Windows only for now; elsewhere `Overlay` does nothing.
"""

from __future__ import annotations

import queue
import sys
import threading
from typing import Callable

from .i18n import font_for_language, t

# Accent colour of each state that shows the badge; any other state hides it.
COLOURS = {"recording": "#e5484d", "transcribing": "#f5a524"}
OFFSET = (18, 22)  # badge position relative to the cursor tip, in pixels
TICK_MS = 33  # ~30 frames a second
SPINNER = "◐◓◑◒"


def look_for(state: str) -> tuple[str, str] | None:
    """The label and colour for a state; None when the badge should be hidden."""
    if state not in COLOURS:
        return None
    return t(f"badge.{state}"), COLOURS[state]


def level_bar(level: float, cells: int = 8) -> int:
    """How many of the level-meter cells to light for a 0..1 microphone level."""
    level = min(max(level, 0.0), 1.0)
    return round(level * cells)


def place_near(cursor: tuple[int, int], size: tuple[int, int], screen: tuple[int, int, int, int]) -> tuple[int, int]:
    """Top-left corner for the badge: below-right of the cursor, flipped to stay on screen.

    screen is (left, top, right, bottom) of the monitor the cursor is on.
    """
    (cx, cy), (w, h), (left, top, right, bottom) = cursor, size, screen
    x, y = cx + OFFSET[0], cy + OFFSET[1]
    if x + w > right:
        x = cx - OFFSET[0] - w
    if y + h > bottom:
        y = cy - OFFSET[1] - h
    return max(x, left), max(y, top)


class Overlay:
    """Thread-safe front end: call set_state() from any thread."""

    def __init__(self, level: Callable[[], float] = lambda: 0.0, log: Callable[[str], None] = print) -> None:
        self._level = level
        self._log = log
        self._commands: queue.Queue[str] = queue.Queue()
        self._thread: threading.Thread | None = None
        self.enabled = sys.platform == "win32"

    def start(self) -> None:
        if self.enabled and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="overlay", daemon=True)
            self._thread.start()

    def set_state(self, state: str) -> None:
        if self._thread is not None:
            self._commands.put(state)

    def stop(self) -> None:
        if self._thread is not None:
            self._commands.put("quit")
            self._thread.join(timeout=2)
            self._thread = None

    # Runs on the overlay thread: every Tk call stays on this thread ----------------
    def _run(self) -> None:
        try:
            _Badge(self._commands, self._level).loop()
        except Exception as exc:  # the badge is a nicety; dictation keeps working without it
            self._log(f"cursor badge disabled: {exc!r}")


class _Badge:
    def __init__(self, commands: queue.Queue[str], level: Callable[[], float]) -> None:
        import tkinter as tk

        self._commands, self._level = commands, level
        self._frame = 0
        self._look: tuple[str, str] | None = None
        self._state = "idle"
        root = self.root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost", True, "-alpha", 0.92)
        bg = "#1f1f23"
        root.configure(bg=bg)
        self.canvas = tk.Canvas(root, width=150, height=30, bg=bg, highlightthickness=1, highlightbackground="#5a5a63")
        self.canvas.pack()
        self._make_click_through()

    def _make_click_through(self) -> None:
        """No focus, no taskbar button, clicks pass through (WS_EX_* styles)."""
        import ctypes

        user32 = ctypes.windll.user32
        self.root.update_idletasks()
        hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
        WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x80, 0x8000000, 0x8
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        self._user32 = user32

    def _cursor_and_screen(self) -> tuple[tuple[int, int], tuple[int, int, int, int]]:
        import ctypes
        from ctypes import wintypes

        pt = wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(pt))

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        monitor = self._user32.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST
        self._user32.GetMonitorInfoW(monitor, ctypes.byref(info))
        r = info.rcWork
        return (pt.x, pt.y), (r.left, r.top, r.right, r.bottom)

    def loop(self) -> None:
        self.root.after(TICK_MS, self._tick)
        self.root.mainloop()

    def _tick(self) -> None:
        try:
            while True:
                command = self._commands.get_nowait()
                if command == "quit":
                    self.root.destroy()
                    return
                self._state = command
                self._look = look_for(command)
                if self._look is None:
                    self.root.withdraw()
                else:
                    self.root.deiconify()
        except queue.Empty:
            pass
        if self._look is not None:
            self._draw()
            self._follow_cursor()
        self.root.after(TICK_MS, self._tick)

    def _draw(self) -> None:
        label, colour = self._look
        c = self.canvas
        c.delete("all")
        self._frame += 1
        if self._state == "recording":
            pulse = 4 + (self._frame // 8) % 2  # dot breathes about twice a second
            c.create_oval(14 - pulse, 15 - pulse, 14 + pulse, 15 + pulse, fill=colour, outline="")
            c.create_text(28, 15, text=label, anchor="w", fill="white", font=(font_for_language("Malgun Gothic"), 10, "bold"))
            lit = level_bar(self._level())
            for i in range(8):
                x = 92 + i * 6
                c.create_rectangle(x, 9, x + 4, 21, outline="", fill=colour if i < lit else "#3a3a40")
        else:
            c.create_text(14, 15, text=SPINNER[(self._frame // 4) % len(SPINNER)], fill=colour, font=("Segoe UI Symbol", 12))
            dots = "." * ((self._frame // 10) % 4)
            c.create_text(28, 15, text=label + dots, anchor="w", fill="white", font=(font_for_language("Malgun Gothic"), 10, "bold"))

    def _follow_cursor(self) -> None:
        cursor, screen = self._cursor_and_screen()
        w, h = self.canvas.winfo_reqwidth(), self.canvas.winfo_reqheight()
        x, y = place_near(cursor, (w, h), screen)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
