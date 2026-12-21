# gemini-dictation

단축키를 누른 채 말하면, Gemini가 받아쓴 글을 지금 커서가 있는 앱에 붙여 넣습니다.
Windows · macOS · Linux에서 돌아가고, 한국어와 영어를 섞어 말해도 됩니다.

## 작동 방식

1. 단축키를 누르고 있는 동안 마이크를 녹음합니다 (16 kHz 모노).
2. 키를 떼면 녹음을 Gemini API로 보냅니다.
3. 받아쓴 글을 클립보드에 넣고 붙여넣기(Ctrl+V / Cmd+V)를 보낸 뒤, 원래 클립보드 내용을 되돌립니다.

| 단축키 기본값 | |
|---|---|
| Windows | `Win + H` (Windows 자체 받아쓰기 대신 이 앱이 받습니다) |
| macOS, Linux | `Ctrl + Alt + Space` |

## 설치와 실행

```bash
uv venv .venv
uv pip install --python .venv -e .
cp .env.example .env      # 필요한 값만 채웁니다
.venv/Scripts/gemini-dictation      # Windows
.venv/bin/gemini-dictation          # macOS / Linux
```

녹음 파일로 시험하기 (단축키·붙여넣기 없이 결과만 출력):

```bash
gemini-dictation --file sample.wav
gemini-dictation --file sample.wav --model gemini-transcribe-live-1 --mode verbatim
```

## 로그인할 때 자동 실행

```bash
gemini-dictation --install-autostart     # 등록하고 지금 바로 백그라운드로 시작
gemini-dictation --status                # 실행 중인지, 로그 파일 위치
gemini-dictation --stop                  # 지금 실행 중인 것 끄기
gemini-dictation --uninstall-autostart   # 자동 실행 해제
```

| OS | 방식 |
|---|---|
| Windows | 시작프로그램 폴더의 바로가기 → `pythonw.exe` (콘솔 창 없음) |
| macOS | launchd LaunchAgent `~/Library/LaunchAgents/com.github.kkweon.gemini-dictation.plist` |
| Linux | systemd 사용자 서비스 `~/.config/systemd/user/gemini-dictation.service` (`graphical-session.target`) |

- 한 번에 하나만 실행됩니다. 두 번째로 켜면 바로 종료합니다 (localhost 47821 포트 사용).
- 백그라운드 실행 로그: Windows `%LOCALAPPDATA%\gemini-dictation\gemini-dictation.log`,
  macOS `~/Library/Logs/gemini-dictation/`, Linux `~/.local/state/gemini-dictation/`
- macOS·Linux의 자동 실행은 셸 환경변수를 물려받지 않습니다. API 키를 `.env`에 넣어 두세요.
- 녹음이 5분을 넘으면 저절로 끝납니다.

## 설정 창

트레이 아이콘을 더블클릭하거나 메뉴의 **설정…**을 누르면 열립니다. 터미널에서는 `python -m gemini_dictation --settings`.

- API 키, 단축키(직접 눌러서 지정), 누르는 방식, 모델, 정리 방식, 언어, 용어, 알림음, 자동 실행을 바꿉니다.
- 저장하면 실행 중인 앱에 바로 적용됩니다. 다시 켤 필요가 없습니다.
- API 키는 운영체제 비밀번호 저장소에 들어갑니다 (Windows 자격 증명 관리자, macOS 키체인, Linux Secret Service). 파일에 평문으로 남지 않습니다.
- 나머지 값은 `%APPDATA%\gemini-dictation\settings.json` (macOS `~/Library/Application Support/gemini-dictation/`, Linux `~/.config/gemini-dictation/`).
- API 키가 하나도 없으면 앱이 켜질 때 설정 창을 엽니다. 트레이 아이콘은 회색입니다.

**값을 고르는 순서**: 설정 창에 저장한 값 → 환경변수 → `.env` → 기본값. 설정 창에서 기본값과 같은 값은 저장하지 않으므로, 손대지 않은 항목은 계속 환경변수·`.env`를 따릅니다.

## 설정 (`.env` 또는 환경변수, 기본값으로 쓰임)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `GEMINI_API_KEY` | (필수) | Gemini API 키. 시스템 환경변수에 있으면 `.env`에 안 넣어도 됩니다. |
| `GEMINI_MODEL` | `gemini-transcribe-1` | 아무 Gemini 모델. 이름에 `live`가 있으면 스트리밍, `transcribe`가 있으면 받아쓰기 전용 API, 그 밖에는 "받아쓰기만 하라"는 지시문과 함께 보냅니다. |
| `DICTATION_MODE` | `smart` | `smart`: 군말 제거, 문장부호, 말로 한 정정 반영. `verbatim`: 들은 그대로. |
| `DICTATION_LANGUAGES` | (비움 = 자동) | 예: `ko-KR,en-US` |
| `DICTATION_VOCABULARY` | | 자주 틀리는 이름·용어, 쉼표로 구분 (최대 1,000개) |
| `DICTATION_HOTKEY` | 위 표 | pynput 형식. `<cmd>`는 Windows 키 / Command 키 |
| `DICTATION_TRIGGER` | `hold` | `hold`: 누르는 동안 녹음. `toggle`: 한 번 눌러 시작, 다시 눌러 끝 |
| `DICTATION_BEEP` | `1` | 녹음 시작·끝 알림음 |
| `DICTATION_TRAY` | `1` | 트레이 아이콘 (파랑 대기, 빨강 녹음 중, 주황 받아쓰는 중, 회색 키 없음; 메뉴: 설정, 로그 보기, 종료) |

진짜 환경변수가 `.env`보다 우선합니다.

## 모델과 비용 (2026-12 기준, 유료 등급)

| 모델 | 방식 | 분당 비용 |
|---|---|---|
| `gemini-transcribe-1` | 키를 뗀 뒤 한 번에 전송 | 약 $0.0032 |
| `gemini-transcribe-live-1` | 말하는 동안 스트리밍 | 약 $0.0064 |

무료 등급에서는 보낸 음성이 Google 제품 개선에 쓰입니다. 결제가 연결된 유료 등급 키를 권장합니다.

## 가족용 설치 파일과 자동 업데이트 (Windows)

- 가족은 `GeminiDictation-win-Setup.exe`를 받아 더블클릭합니다. 관리자 권한 없이 `%LOCALAPPDATA%\GeminiDictation`에 설치되고, 로그인할 때 자동으로 켜집니다.
- 서명하지 않은 파일이라 처음에 "Windows의 PC 보호" 창이 뜹니다. **추가 정보 → 실행**을 누르면 됩니다.
- 설치된 앱은 켤 때와 6시간마다 새 버전을 확인합니다. 새 버전은 바뀐 부분만 받아 두었다가, 다음에 켤 때 적용됩니다. 트레이 메뉴의 "업데이트 … 설치 후 다시 시작"으로 바로 적용할 수도 있습니다.
- 제거: Windows 설정 → 앱 → Gemini Dictation. 설정 파일(`%APPDATA%\gemini-dictation`)과 저장한 API 키는 남습니다.

새 버전 내기 (개발자):

1. `src/gemini_dictation/__init__.py`의 `__version__`을 올리고 커밋합니다.
2. `powershell -File packaging\release_windows.ps1`

빌드에는 .NET 8 SDK와 `vpk`(Velopack 도구, Python `velopack` 패키지와 같은 버전)가 필요합니다. 패키지는 공개 저장소 `kkweon/gemini-dictation-releases`에 올라가고, 소스는 비공개로 남습니다.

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
