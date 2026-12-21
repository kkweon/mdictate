# mdictate (micro dictate)

단축키를 한 번 누르고 말한 뒤 다시 누르면, Gemini가 받아쓴 글을 지금 커서가 있는 앱에 붙여 넣습니다.
Windows · macOS · Linux에서 돌아가고, 한국어와 영어를 섞어 말해도 됩니다.

*Press a hotkey, speak, press it again: Gemini transcribes your voice and types it where your cursor is.
Korean and English (mixed is fine), Windows · macOS · Linux. The app's screens follow your OS language.*

| 듣는 중 (말하는 동안) | 받아쓰는 중 (Gemini가 처리하는 동안) |
|---|---|
| ![듣는 중: 빨간 점과 소리 크기 막대](docs/images/badge_recording.png) | ![받아쓰는 중: 도는 표시](docs/images/badge_transcribing.png) |

커서 옆에 작은 표시가 떠서, 지금 듣는 중인지 받아쓰는 중인지 알 수 있습니다. 표시는 클릭을 가로채지 않고, 쓰던 창의 포커스도 뺏지 않습니다.

## 설치 (Windows, 그냥 쓰기)

1. [**mdictate-win-Setup.exe 받기**](https://github.com/kkweon/mdictate/releases/latest/download/mdictate-win-Setup.exe) (최신 릴리스)
2. 더블클릭합니다. 관리자 권한은 필요 없습니다.
3. "Windows의 PC 보호" 창이 뜨면 **추가 정보** → **실행**을 누릅니다 (서명하지 않은 앱이라 뜹니다).
4. 설정 창의 **새 키** 칸에 [Gemini API 키](https://aistudio.google.com/apikey)를 붙여 넣고 **저장**을 누릅니다.
5. **Win + H**를 누르고 말한 뒤, 다시 누릅니다.

새 버전은 백그라운드에서 받아 두고, 다음에 켤 때(또는 설정 창의 업데이트 버튼으로) 설치됩니다.

## 작동 방식

1. 단축키를 한 번 누르면 마이크 녹음을 시작합니다 (16 kHz 모노). 설정에서 "누르는 동안 녹음"으로 바꿀 수 있습니다.
2. 다시 누르면 녹음을 Gemini API로 보냅니다. 5분이 지나면 저절로 멈춥니다.
3. 받아쓴 글을 클립보드에 넣고 붙여넣기(Ctrl+V / Cmd+V)를 보낸 뒤, 원래 클립보드 내용을 되돌립니다.

| 단축키 기본값 | |
|---|---|
| Windows | `Win + H` (Windows 자체 받아쓰기 대신 이 앱이 받습니다) |
| macOS, Linux | `Ctrl + Alt + Space` |

## 소스에서 실행 (개발용)

```bash
uv venv .venv
uv pip install --python .venv -e .
cp .env.example .env      # 필요한 값만 채웁니다
.venv/Scripts/mdictate      # Windows
.venv/bin/mdictate          # macOS / Linux
```

녹음 파일로 시험하기 (단축키·붙여넣기 없이 결과만 출력):

```bash
mdictate --file sample.wav
mdictate --file sample.wav --model gemini-transcribe-live-1 --mode verbatim
```

## 로그인할 때 자동 실행

```bash
mdictate --install-autostart     # 등록하고 지금 바로 백그라운드로 시작
mdictate --status                # 실행 중인지, 로그 파일 위치
mdictate --stop                  # 지금 실행 중인 것 끄기
mdictate --uninstall-autostart   # 자동 실행 해제
```

| OS | 방식 |
|---|---|
| Windows | 시작프로그램 폴더의 바로가기 → `pythonw.exe` (콘솔 창 없음) |
| macOS | launchd LaunchAgent `~/Library/LaunchAgents/com.github.kkweon.mdictate.plist` |
| Linux | systemd 사용자 서비스 `~/.config/systemd/user/mdictate.service` (`graphical-session.target`) |

- 한 번에 하나만 실행됩니다. 두 번째로 켜면 바로 종료합니다 (localhost 47821 포트 사용).
- 백그라운드 실행 로그: Windows `%LOCALAPPDATA%\mdictate\mdictate.log`,
  macOS `~/Library/Logs/mdictate/`, Linux `~/.local/state/mdictate/`
- macOS·Linux의 자동 실행은 셸 환경변수를 물려받지 않습니다. API 키를 `.env`에 넣어 두세요.
- 녹음이 5분을 넘으면 저절로 끝납니다.

## 설정 창

트레이 아이콘을 더블클릭하거나 메뉴의 **설정…**을 누르면 열립니다. 터미널에서는 `python -m mdictate --settings`.

![설정 창 (한국어, 밝은 테마)](docs/images/settings-ko.png)

<details><summary>영어 · 어두운 테마 / 변경 내역 창</summary>

![Settings window (English, dark)](docs/images/settings-en-dark.png)

![변경 내역 창](docs/images/whats-new.png)

</details>

- 두 칸으로 나뉩니다. 왼쪽은 받아쓰기(단축키, 누르는 방식, 모델, 정리 방식)와 인식 정확도(언어, 용어), 오른쪽은 API 키, 일반(화면 언어, 커서 옆 표시, 알림음, 자동 실행, 트레이 아이콘), 업데이트입니다.
- Windows 11 모양(sv-ttk)이고, 운영체제가 어두운 테마면 어둡게 나옵니다.
- 맨 위에 지금 쓰는 버전이 나옵니다. 트레이 메뉴 첫 줄에도 있습니다.
- **업데이트**: 평소에는 "현재 버전"과 **업데이트 확인** 버튼만 보입니다. 새 버전을 받아 두면 그때만 **0.x.x(으)로 업데이트** 버튼이 나오고, 누르면 설치한 뒤 앱이 다시 켜집니다. 설치 파일로 깐 앱에서만 동작합니다.
- **변경 내역 보기**: 버전마다 바뀐 점을 원할 때만 엽니다(업데이트 뒤 저절로 뜨지 않음).
- 화면 언어는 기본이 자동(운영체제 표시 언어가 한국어면 한국어, 그 밖에는 영어)이고, 설정 창의 "화면 언어"에서 고정할 수 있습니다.
- 트레이 아이콘을 숨기면, mdictate를 한 번 더 실행해 설정 창을 엽니다.
- 저장하면 실행 중인 앱에 바로 적용됩니다. 다시 켤 필요가 없습니다.
- API 키는 운영체제 비밀번호 저장소에 들어갑니다 (Windows 자격 증명 관리자, macOS 키체인, Linux Secret Service). 파일에 평문으로 남지 않습니다.
- 나머지 값은 `%APPDATA%\mdictate\settings.json` (macOS `~/Library/Application Support/mdictate/`, Linux `~/.config/mdictate/`).
- API 키가 하나도 없으면 앱이 켜질 때 설정 창을 엽니다. 트레이 아이콘은 회색입니다.

**값을 고르는 순서**: 설정 창에 저장한 값 → 환경변수 → `.env` → 기본값. 아래 표의 모든 항목은 설정 창에서도 바꿀 수 있고, 환경변수는 그 기본값일 뿐입니다. 설정 창에서 기본값과 같은 값은 저장하지 않으므로, 손대지 않은 항목은 계속 환경변수·`.env`를 따릅니다.

## 설정 (`.env` 또는 환경변수, 기본값으로 쓰임)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `GEMINI_API_KEY` | (필수) | Gemini API 키 (여러 앱이 함께 쓰는 공통 이름). 시스템 환경변수에 있으면 `.env`에 안 넣어도 됩니다. |
| `MDICTATE_API_KEY` | | 이 앱에만 다른 키를 쓸 때. 있으면 `GEMINI_API_KEY`보다 먼저 씁니다. |
| `MDICTATE_MODEL` | `gemini-transcribe-1` | 아무 Gemini 모델. 이름에 `live`가 있으면 스트리밍, `transcribe`가 있으면 받아쓰기 전용 API, 그 밖에는 "받아쓰기만 하라"는 지시문과 함께 보냅니다. |
| `MDICTATE_MODE` | `smart` | `smart`: 군말 제거, 문장부호, 말로 한 정정 반영. `verbatim`: 들은 그대로. |
| `MDICTATE_LANGUAGES` | (비움 = 자동) | 예: `ko-KR,en-US` |
| `MDICTATE_VOCABULARY` | | 자주 틀리는 이름·용어, 쉼표로 구분 (최대 1,000개) |
| `MDICTATE_HOTKEY` | 위 표 | pynput 형식. `<cmd>`는 Windows 키 / Command 키 |
| `MDICTATE_TRIGGER` | `toggle` | `toggle`: 한 번 눌러 시작, 다시 눌러 끝. `hold`: 누르는 동안 녹음 |
| `MDICTATE_BEEP` | `1` | 녹음 시작·끝 알림음 |
| `MDICTATE_OVERLAY` | `1` | 마우스 커서 옆 상태 표시 (듣는 중 / 받아쓰는 중, Windows) |
| `MDICTATE_UI_LANGUAGE` | `auto` | 화면 언어: `auto`(운영체제가 한국어면 한국어, 그 밖에는 영어), `ko`, `en` |
| `MDICTATE_TRAY` | `1` | 트레이 아이콘 (파랑 대기, 빨강 녹음 중, 주황 받아쓰는 중, 회색 키 없음; 메뉴: 설정, 로그 보기, 종료) |

진짜 환경변수가 `.env`보다 우선합니다.

## 모델과 비용 (2026-12 기준, 유료 등급)

| 모델 | 방식 | 분당 비용 |
|---|---|---|
| `gemini-transcribe-1` | 키를 뗀 뒤 한 번에 전송 | 약 $0.0032 |
| `gemini-transcribe-live-1` | 말하는 동안 스트리밍 | 약 $0.0064 |

무료 등급에서는 보낸 음성이 Google 제품 개선에 쓰입니다. 결제가 연결된 유료 등급 키를 권장합니다.

## 가족용 설치 파일과 자동 업데이트 (Windows)

- 가족은 `mdictate-win-Setup.exe`를 받아 더블클릭합니다. **관리자 권한이 필요 없습니다.** `%LOCALAPPDATA%\mdictate`에 설치되고, 자동 실행·설정·API 키도 모두 그 사용자 영역에 저장됩니다. 로그인할 때 자동으로 켜집니다.
- 서명하지 않은 파일이라 처음에 "Windows의 PC 보호" 창이 뜹니다. **추가 정보 → 실행**을 누르면 됩니다.
- 설치된 앱은 켤 때와 6시간마다 새 버전을 확인합니다. 새 버전은 바뀐 부분만 받아 두었다가, 다음에 켤 때 적용됩니다. 트레이 메뉴의 "업데이트 … 설치 후 다시 시작"으로 바로 적용할 수도 있습니다.
- 제거: Windows 설정 → 앱 → mdictate. 설정 파일(`%APPDATA%\mdictate`)과 저장한 API 키는 남습니다.

새 버전 내기 (개발자): **버전 번호를 손으로 바꾸지 않습니다.**

- 모든 커밋은 [Conventional Commits](https://www.conventionalcommits.org/) 형식으로 씁니다: `feat: …`, `fix: …`, `docs: …`, `ci: …` 등. 형식이 틀리면 `.githooks/commit-msg`가 커밋을 막습니다.
- `main`에 push하면 CI가 테스트를 돌린 뒤 python-semantic-release가 커밋들을 읽어 버전을 정합니다.
  - `feat` → 0.**x**.0, `fix`·`perf` → 0.0.**x**, `!` 또는 `BREAKING CHANGE` → 큰 변경 (0.x 동안은 가운데 숫자).
  - `docs`·`ci`·`test`·`refactor`·`chore`만 있으면 새 버전을 만들지 않습니다.
- 새 버전이 정해지면 CI가 `mdictate/__init__.py`와 `CHANGELOG.md`를 고쳐 커밋하고, `vX.Y.Z` 태그와 GitHub Release를 만든 뒤 Windows 설치 파일을 붙입니다.

로컬에서 설치 파일만 만들어 보려면 `powershell -File packaging\build_windows.ps1` (.NET 8 SDK와 `vpk` 1.2.161 필요).
## 운영체제별 참고

- **Windows**: 저수준 키보드 훅으로 단축키를 가로챕니다. 관리자 권한으로 실행된 앱 위에서는 단축키와 붙여넣기가 막힐 수 있습니다.
- **macOS**: 처음 실행 때 터미널(또는 실행한 앱)에 "마이크"와 "손쉬운 사용" 권한을 줘야 합니다.
- **Linux X11**: 그대로 동작합니다.
- **Linux Wayland**: 보안 정책상 전역 단축키와 다른 창 입력이 막혀 있어 다른 경로를 씁니다.
  - `uv pip install --python .venv -e ".[wayland]"` (evdev)
  - `sudo usermod -aG input $USER` 후 다시 로그인
  - 붙여넣기용 `wtype` 또는 `ydotool`, 클립보드용 `wl-clipboard` 설치

## API 키 보호

- `.env`는 `.gitignore`에 들어 있습니다.
- `.githooks/pre-commit`이 커밋에 Google API 키 형태(`AIza...`)가 있으면 커밋을 막습니다. 클론한 뒤 한 번 켜 주세요:

```bash
git config core.hooksPath .githooks
```

이 설정으로 키 차단(`pre-commit`)과 커밋 메시지 형식 검사(`commit-msg`)가 함께 켜집니다.
