# 구조

폴더: 저장소 맨 위의 `mdictate/`가 앱 코드와 테스트, `packaging/`이 설치 파일 빌드, `docs/`가 문서입니다. 의미 없는 중간 폴더(`src/`, `tests/`)는 두지 않습니다.

한 프로세스가 백그라운드에서 돌고, 설정 창은 따로 뜨는 두 번째 프로세스입니다.
둘은 `127.0.0.1:47821` 로컬 포트로만 이야기합니다.

```mermaid
flowchart LR
  subgraph main["백그라운드 앱 (app.py)"]
    HK["hotkey.py<br/>단축키 감지"] -->|누름/뗌| D["Dictation<br/>(app.py)"]
    D --> AU["audio.py<br/>마이크 녹음"]
    D --> TR["transcriber.py<br/>Gemini 호출"]
    D --> OUT["output.py<br/>붙여넣기"]
    D --> TRAY["tray.py<br/>트레이 아이콘"]
    D --> OV["overlay.py<br/>커서 옆 상태 표시"]
    CS["ControlServer<br/>(app.py)"] -->|stop / reload / pause / resume / update-*| D
  end
  CFG["config.py<br/>설정 읽기"] --> D
  UI["settings_ui.py<br/>설정 창 (별도 프로세스)"] -->|저장| FILES[("settings.json<br/>+ 비밀번호 저장소")]
  UI -->|reload| CS
  FILES --> CFG
  ENV[(".env / 환경변수")] --> CFG
  AS["autostart.py<br/>로그인 시 실행 등록"] -.-> main
  TR --> GEM(("Gemini API"))
```

## 모듈별 역할

| 모듈 | 하는 일 | 운영체제·모델별로 갈리는 부분 |
|---|---|---|
| `app.py` | 부품을 연결만 함. 시작·종료, 로그, 중복 실행 방지, 제어 명령 처리 | 없음 |
| `config.py` | 설정 값을 한곳에서 결정: 설정 창 → 환경변수 → `.env` → 기본값 | 설정 폴더 위치 |
| `hotkey.py` | 단축키 누름·뗌을 알림. 설정 창의 "단축키 직접 누르기"도 여기 | Windows 저수준 훅 / macOS·X11 pynput / Wayland evdev |
| `audio.py` | 16 kHz 녹음, WAV 변환, 무음 판정, 마이크 크기, 알림음 | 없음 (sounddevice) |
| `transcriber.py` | 음성 → 글자 | 모델 이름으로 고름: transcribe / live / 일반 모델 |
| `output.py` | 클립보드에 넣고 붙여넣기, 원래 클립보드 복원 | Ctrl+V / Cmd+V / wtype·ydotool |
| `tray.py` | 상태 아이콘과 메뉴 (설정, 로그, 종료) | pystray가 처리 |
| `i18n.py` | 화면 문구 전부 (한국어·영어 쌍), 운영체제 표시 언어로 고름 | 없음 (빠진 번역은 테스트가 잡음) |
| `changelog.py` | CHANGELOG.md(semantic-release가 씀, 설치 파일에 포함)를 "변경 내역 보기"용 줄로 바꿈 | 없음 |
| `overlay.py` | 커서 옆 작은 표시: 듣는 중(빨강, 마이크 막대) / 받아쓰는 중(주황). 포커스를 뺏지 않고 클릭은 통과 | 자기 스레드의 Tk 창, 오류 나면 끄고 로그만 남김 (받아쓰기는 계속) |
| `settings_ui.py` | 설정 창 (tkinter) | 없음 |
| `autostart.py` | 로그인 시 자동 실행 등록·해제 | 시작프로그램 바로가기 / launchd / systemd |

## 지키는 규칙

- **갈리는 부분은 한 모듈 안에서 같은 모양의 클래스로**: 예를 들어 단축키는 `_WindowsHook`, `_PynputListener`, `_EvdevListener`가 모두 `start/stop`을 갖고, `HotkeyListener`가 하나를 고릅니다. 새 운영체제·모델은 그 모듈에 클래스 하나를 더하면 됩니다.
- **`app.py`는 운영체제를 모름**: `sys.platform` 분기는 각 모듈 안에만 둡니다.
- **설정은 `config.resolve()` 하나로만 읽음**: 다른 곳은 환경변수를 직접 읽지 않습니다.
- **모든 설정은 설정 창에서 바꿀 수 있음, 환경변수는 기본값일 뿐**: 새 설정을 더하면 `config.ENV_NAMES`와 `settings_ui.FIELDS` 둘 다에 넣습니다. 한쪽에만 있으면 `settings_ui_test.py`가 실패합니다. 예외는 개발·시험용 `MDICTATE_UPDATE_URL` 하나입니다.
- **키보드 훅 안에서는 일을 하지 않음**: 훅 콜백은 큐에 넣고 바로 돌아갑니다. 느리면 Windows가 훅을 끊습니다.

## 멈춤·좀비 프로세스 방지

| 위험 | 막는 방법 |
|---|---|
| 두 번 켜짐 | 제어 포트를 독점 사용. 두 번째 실행은 바로 끝남 |
| 녹음이 안 끝남 | 5분 지나면 자동 종료 |
| Gemini 응답이 안 옴 | 요청 60초 제한, 실시간 세션도 제한 시간 뒤 취소 |
| Windows가 단축키 훅을 몰래 끊음 | 쉬는 동안 10분마다 훅을 새로 설치 |
| 종료가 오디오 드라이버·네트워크에서 걸림 | 종료 시작 5초 뒤 강제 종료 |
| 설정을 바꿀 때 이전 부품이 남음 | 받아쓰기 중이면 끝날 때까지 기다렸다가 교체, 이전 실시간 세션 스레드 정리 |

Windows에서 `pythonw.exe`가 2개 보이는 것은 정상입니다. 가상환경의 실행기와 실제 파이썬이며, 실행기는 자식이 끝나면 같이 끝납니다.

## 시험

- 테스트 파일은 검사하는 소스 바로 옆에 둡니다: `hotkey.py` ↔ `hotkey_test.py`, `config.py` ↔ `config_test.py`. 따로 `tests/` 폴더는 두지 않습니다.
- 테스트 이름과 본문은 BDD 방식입니다: `test_given_<상황>_when_<행동>_then_<결과>`, 본문은 `# Given / # When / # Then` 순서. 테스트 하나만 읽어도 무엇을 확인하는지 알 수 있게 씁니다.
- 실행: 저장소 맨 위에서 `pytest`. 설치 파일과 wheel에는 `*_test.py`가 들어가지 않습니다.
- 지금 다루는 것: 단축키 처리(가짜 키 이벤트로 Win+H 가로채기, 훅 재설치, 누르는 방식), 설정 우선순위.
- 수동: `python -m mdictate --file 녹음.wav`로 모델만 따로 시험.
