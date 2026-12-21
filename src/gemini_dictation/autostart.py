"""Start at login, using each OS's native mechanism.

- Windows: shortcut in the user's Startup folder, launching pythonw.exe (no console window).
- macOS:   launchd LaunchAgent (~/Library/LaunchAgents/*.plist), RunAtLoad + KeepAlive on crash.
- Linux:   systemd user service bound to graphical-session.target (needs the desktop session's
           DISPLAY / WAYLAND_DISPLAY, which GNOME and KDE export to the systemd user manager).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP_ID = "gemini-dictation"
LABEL = "com.github.kkweon.gemini-dictation"
PROJECT_DIR = Path(__file__).resolve().parents[2]


def _python(windowless: bool) -> str:
    exe = Path(sys.executable)
    if windowless and sys.platform == "win32":
        candidate = exe.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def launch_command(windowless: bool = True) -> tuple[str, list[str], Path]:
    """(program, arguments, working folder) that starts the app in the background.

    Installed build: the app's own executable. Velopack updates replace the contents of the
    `current` folder in place, so this path stays valid across updates.
    Source checkout: python -m gemini_dictation.
    """
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)  # ...\GeminiDictation\current\GeminiDictation.exe
        return str(exe), [], exe.parent
    return _python(windowless), ["-m", "gemini_dictation"], PROJECT_DIR


# Windows -----------------------------------------------------------------------
def _startup_shortcut() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup" / "Gemini Dictation.lnk"


def _install_windows() -> str:
    link = _startup_shortcut()
    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:GD_LINK);"
        "$s.TargetPath=$env:GD_TARGET;$s.Arguments=$env:GD_ARGS;"
        "$s.WorkingDirectory=$env:GD_DIR;$s.Description='Gemini push-to-talk dictation';$s.Save()"
    )
    exe, args, workdir = launch_command()
    env = dict(os.environ, GD_LINK=str(link), GD_TARGET=exe, GD_ARGS=" ".join(args), GD_DIR=str(workdir))
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True, env=env)
    return str(link)


def _uninstall_windows() -> str:
    link = _startup_shortcut()
    link.unlink(missing_ok=True)
    return str(link)


def _start_windows() -> None:
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    exe, args, workdir = launch_command()
    subprocess.Popen([exe, *args], cwd=workdir, creationflags=flags, close_fds=True)


# macOS -------------------------------------------------------------------------
def _plist_path() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def _install_macos() -> str:
    from .app import log_path

    exe, args, workdir = launch_command(windowless=False)
    path = _plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path()
    path.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>{"".join(f"<string>{part}</string>" for part in [exe, *args])}</array>
  <key>WorkingDirectory</key><string>{workdir}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>{log}</string>
  <key>StandardErrorPath</key><string>{log}</string>
</dict>
</plist>
""",
        encoding="utf-8",
    )
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(path)], check=False, capture_output=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(path)], check=True)
    return str(path)


def _uninstall_macos() -> str:
    path = _plist_path()
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(path)], check=False, capture_output=True)
    path.unlink(missing_ok=True)
    return str(path)


# Linux -------------------------------------------------------------------------
def _unit_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "systemd/user" / f"{APP_ID}.service"


def _install_linux() -> str:
    if not shutil.which("systemctl"):
        raise SystemExit("systemctl not found: this Linux has no systemd user session")
    exe, args, workdir = launch_command(windowless=False)
    path = _unit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""[Unit]
Description=Gemini push-to-talk dictation
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
WorkingDirectory={workdir}
ExecStart={" ".join([exe, *args])}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=graphical-session.target
""",
        encoding="utf-8",
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", f"{APP_ID}.service"], check=True)
    return str(path)


def _uninstall_linux() -> str:
    path = _unit_path()
    subprocess.run(["systemctl", "--user", "disable", "--now", f"{APP_ID}.service"], check=False)
    path.unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    return str(path)


# Public ------------------------------------------------------------------------
def is_installed() -> bool:
    if sys.platform == "win32":
        return _startup_shortcut().exists()
    if sys.platform == "darwin":
        return _plist_path().exists()
    return _unit_path().exists()


def install(start_now: bool = True) -> str:
    """Register start-at-login. On macOS and Linux this also starts it now."""
    if sys.platform == "win32":
        where = _install_windows()
        if start_now:
            _start_windows()
        return where
    if sys.platform == "darwin":
        return _install_macos()
    return _install_linux()


def uninstall() -> str:
    if sys.platform == "win32":
        return _uninstall_windows()
    if sys.platform == "darwin":
        return _uninstall_macos()
    return _uninstall_linux()
