# mdictate (micro dictate)

Press a hotkey, speak, press it again: Gemini transcribes what you said and types it into whatever app your cursor is in.
Runs on Windows, macOS and Linux. Tested with English and Korean (including both mixed in one sentence) and Mandarin Chinese.
The app's own screens are in English, Korean or Chinese (Simplified), following your OS language.

| Listening (while you speak) | Transcribing (while Gemini works) |
|---|---|
| ![Listening: red dot and a level meter next to the text cursor](docs/images/badge-listening.png) | ![Transcribing: a spinner next to the text cursor](docs/images/badge-transcribing.png) |

A small badge next to the mouse cursor shows whether mdictate is listening or transcribing.
It never takes clicks or keyboard focus away from the window you are typing in.

## Install (Windows)

1. [**Download mdictate-win-Setup.exe**](https://github.com/kkweon/mdictate/releases/latest/download/mdictate-win-Setup.exe) (latest release).
2. Double-click it. No administrator rights are needed.
3. If "Windows protected your PC" appears, click **More info** → **Run anyway**. It appears because the app is not code-signed.
4. In the settings window, paste a [Gemini API key](https://aistudio.google.com/apikey) into **New key** and click **Save**.
5. Press **Win + H**, speak, and press **Win + H** again.

New versions download in the background and install the next time mdictate starts, or right away from the settings window.

On macOS and Linux, run it from source (below).

## How it works

1. Press the hotkey once to start recording from the microphone (16 kHz mono). In settings you can switch to "record while held".
2. Press it again to send the recording to the Gemini API. Recording stops by itself after 5 minutes.
3. mdictate puts the text on the clipboard, sends paste (Ctrl+V / Cmd+V), then restores what was on the clipboard before.

| Default hotkey | |
|---|---|
| Windows | `Win + H` (mdictate takes it over from Windows' built-in dictation) |
| macOS, Linux | `Ctrl + Alt + Space` |

## Settings window

Double-click the tray icon, or choose **Settings…** in its menu. From a terminal: `python -m mdictate --settings`.

![Settings window (English, light theme)](docs/images/settings.png)

<details><summary>Dark theme · Korean and Chinese screens · What's new</summary>

![Settings window, dark theme](docs/images/settings-dark.png)

![Settings window in Korean](docs/images/settings-korean.png)

![Settings window in Chinese, dark theme](docs/images/settings-chinese.png)

![What's new window](docs/images/whats-new.png)

</details>

- Left column: **Dictation** (shortcut, how to press, model, cleanup) and **Accuracy** (languages, vocabulary).
  Right column: **Gemini API key**, **General** (screen language, cursor badge, beep, start at sign-in, tray icon) and **Updates**.
- Windows 11 look (sv-ttk). It turns dark when your OS uses the dark theme.
- The version you run is shown at the top, and on the first line of the tray menu.
- **Updates**: normally just your version and a **Check for updates** button.
  Only once a newer version has been downloaded does an **Update to x.y.z** button appear; it installs the update and restarts mdictate.
  This works in the installed app only.
- **What's new** opens the changelog when you want it. Nothing pops up after an update.
- **Screen language** is automatic by default (Korean or Chinese if your OS display language is one of them, English otherwise). You can pin it here.
- If you hide the tray icon, run mdictate again to open this window.
- **Save** applies at once to the running app. No restart needed.
- The API key goes into the OS password store (Windows Credential Manager, macOS Keychain, Linux Secret Service), never into a plain-text file.
- Everything else is saved in `%APPDATA%\mdictate\settings.json` (macOS `~/Library/Application Support/mdictate/`, Linux `~/.config/mdictate/`).
- If there is no API key at all, mdictate opens this window when it starts, and the tray icon is grey.

**Where a value comes from**: the settings window → environment variables → `.env` → built-in default.
Every option in the table below can be changed in the settings window; environment variables only set the defaults.
The settings window does not save a value equal to its default, so options you never touched keep following your environment variables and `.env`.

## Options (`.env` or environment variables, used as defaults)

| Name | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | (required) | Gemini API key, the common name many apps share. If it is set system-wide, you don't need it in `.env`. |
| `MDICTATE_API_KEY` | | A separate key for mdictate only. Used before `GEMINI_API_KEY` when set. |
| `MDICTATE_MODEL` | `gemini-transcribe-1` | Any Gemini model. A name with `live` streams; a name with `transcribe` uses the transcription API; any other model gets a "transcribe only" instruction. |
| `MDICTATE_MODE` | `smart` | `smart`: drops filler words, adds punctuation, applies spoken corrections. `verbatim`: exactly what was said. |
| `MDICTATE_LANGUAGES` | (empty = detect) | e.g. `en-US,ko-KR` |
| `MDICTATE_VOCABULARY` | | Names and terms it often gets wrong, comma-separated (up to 1,000) |
| `MDICTATE_HOTKEY` | see above | pynput format. `<cmd>` is the Windows key / Command key |
| `MDICTATE_TRIGGER` | `toggle` | `toggle`: press to start, press again to stop. `hold`: record while held |
| `MDICTATE_BEEP` | `1` | Beep when recording starts and stops |
| `MDICTATE_OVERLAY` | `1` | Status badge next to the mouse cursor (listening / transcribing; Windows) |
| `MDICTATE_UI_LANGUAGE` | `auto` | Screen language: `auto` (Korean or Chinese if the OS is, else English), `ko`, `en`, `zh` |
| `MDICTATE_TRAY` | `1` | Tray icon (blue idle, red recording, orange transcribing, grey no key; menu: Settings, Open log, Quit) |

Real environment variables win over `.env`.

## Models and cost (December 2026, paid tier)

| Model | How | Cost per minute |
|---|---|---|
| `gemini-transcribe-1` | Sent in one piece after you stop | about $0.0032 |
| `gemini-transcribe-live-1` | Streamed while you speak | about $0.0064 |

On the free tier, Google may use the audio you send to improve its products. A key on a paid (billing-enabled) tier is recommended.

## Run from source

```bash
uv venv .venv
uv pip install --python .venv -e .
cp .env.example .env      # fill in only what you need
.venv/Scripts/mdictate      # Windows
.venv/bin/mdictate          # macOS / Linux
```

Try it on a recording (prints the text; no hotkey, no paste):

```bash
mdictate --file sample.wav
mdictate --file sample.wav --model gemini-transcribe-live-1 --mode verbatim
```

### Start at sign-in

```bash
mdictate --install-autostart     # register, and start in the background now
mdictate --status                # is it running, and where is the log
mdictate --stop                  # stop the running copy
mdictate --uninstall-autostart   # stop starting at sign-in
```

| OS | How |
|---|---|
| Windows | Shortcut in the Startup folder → `pythonw.exe` (no console window) |
| macOS | launchd LaunchAgent `~/Library/LaunchAgents/com.github.kkweon.mdictate.plist` |
| Linux | systemd user service `~/.config/systemd/user/mdictate.service` (`graphical-session.target`) |

- Only one copy runs at a time (it uses localhost port 47821). Starting it again while it runs opens the settings window instead.
- Background log: Windows `%LOCALAPPDATA%\mdictate\mdictate.log`, macOS `~/Library/Logs/mdictate/`, Linux `~/.local/state/mdictate/`.
- On macOS and Linux, the autostart service does not inherit your shell's environment variables. Put the API key in `.env` or the settings window.

## OS notes

- **Windows**: the hotkey uses a low-level keyboard hook. Over apps running as administrator, the hotkey and paste may be blocked.
- **macOS**: on first run, give the terminal (or whatever launched mdictate) **Microphone** and **Accessibility** permission.
- **Linux X11**: works as is.
- **Linux Wayland**: global hotkeys and typing into other windows are blocked by design, so mdictate takes another route:
  - `uv pip install --python .venv -e ".[wayland]"` (evdev)
  - `sudo usermod -aG input $USER`, then sign in again
  - install `wtype` or `ydotool` for paste, and `wl-clipboard` for the clipboard

## Installer and auto-update (Windows)

- The installer needs **no administrator rights**. It installs into `%LOCALAPPDATA%\mdictate`, and autostart, settings and the API key all stay in that user's profile. mdictate starts at sign-in.
- The installed app checks for a new version at start and every 6 hours. It downloads only what changed and applies it at the next start.
  You can also apply it right away from the settings window or the tray menu.
- Uninstall: Windows Settings → Apps → mdictate. Your settings (`%APPDATA%\mdictate`) and the saved API key are kept.

## Releasing (for developers)

**Never edit the version number by hand.**

- Every commit follows [Conventional Commits](https://www.conventionalcommits.org/): `feat: …`, `fix: …`, `docs: …`, `ci: …`, and so on.
  `.githooks/commit-msg` rejects any other message.
- A push to `main` runs the tests on every OS, then python-semantic-release reads the commits and picks the version:
  - `feat` → 0.**x**.0; `fix` and `perf` → 0.0.**x**; `!` or `BREAKING CHANGE` → a major change (the middle number while on 0.x).
  - Only `docs`, `ci`, `test`, `refactor` or `chore` commits → no new version.
- With a new version, CI updates `mdictate/__init__.py` and `CHANGELOG.md`, tags `vX.Y.Z`, creates the GitHub Release, and attaches the Windows installer and update packages.
  The release notes start with install steps in Korean, English and Chinese.

To build the installer locally: `powershell -File packaging\build_windows.ps1` (needs the .NET 8 SDK and `vpk` 1.2.161).

## Keeping the API key out of git

- `.env` is in `.gitignore`.
- `.githooks/pre-commit` blocks any commit that contains a Google API key (`AIza...`). Turn the hooks on once after cloning:

```bash
git config core.hooksPath .githooks
```

This turns on both the key check (`pre-commit`) and the commit-message check (`commit-msg`).

How the code is organised (in Korean for now): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
