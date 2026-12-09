# DragPaper — 드래그 수집 & AI 정리 문서

![CI](../../actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

여기저기서 드래그(또는 복사)한 텍스트를 모아 두었다가, 버튼 한 번으로 AI가 **이해하기 쉬운 정리 문서(Markdown)** 를 만들어 줍니다.
Windows / macOS 모두 지원 (Linux X11도 대부분 동작).

> **📌 안내**
> - 이 프로젝트는 **제가 개인적으로 사용하기 위해 만든 도구**입니다. 필요에 따라 자유롭게 사용·수정하셔도 되지만, 개인 용도에 맞춰져 있어 모든 환경에서의 동작을 보장하지는 않습니다.
> - 이 프로젝트의 코드와 문서는 **AI(Anthropic Claude, Claude Code)를 활용해 작성**되었습니다.

## 주요 기능

- **두 가지 수집 방식** — 드래그 후 단축키 / 복사할 때마다 자동 수집
- **로컬 LLM 또는 클라우드 API** — Ollama, LM Studio 등 OpenAI 호환 서버, OpenAI, Claude, Gemini
- **이해하기 쉬운 문서** — 핵심 요약 · 개념 설명 · 주제별 정리 · 용어집 구조로 재구성
- **긴 자료도 OK** — 분량이 많으면 나눠 읽고 하나로 통합
- 수집 항목 편집·순서 변경, 재실행 후에도 유지

## 설치 및 실행

필요: Python 3.10 이상 (macOS는 python.org 설치본 권장 — Tk 포함)

```bash
git clone <이 저장소 주소>
cd drag_paper
```

- **Windows**: `run_windows.bat` 더블클릭
- **macOS**: 터미널에서 `chmod +x run_mac.command` 한 번 실행 후 `run_mac.command` 더블클릭

직접 실행:
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip ...
.venv/bin/python app.py
```

## 사용법

1. 텍스트를 모읍니다 (설정 → 수집 방식에서 선택)
   - **드래그 후 단축키**: 텍스트를 드래그하고 단축키(기본: Windows `Ctrl+Alt+C`, Mac `Cmd+Shift+E`)를 누르면 수집. 기존 클립보드 내용은 자동 복원됩니다.
   - **클립보드 감지**: 평소처럼 `Ctrl/Cmd+C`로 복사할 때마다 자동 수집.
2. 목록에서 순서 변경(▲▼), 삭제, 내용 수정이 가능합니다.
3. (선택) "문서 주제 / 추가 요청" 칸에 예: `운영체제 시험 대비용으로 정리` 입력
4. **📄 정리 문서 만들기** → 저장 폴더(기본 `문서/DragPaper`)에 `.md` 파일로 저장되고 결과 창이 열립니다. 문서 끝에는 원본 수집 자료가 접힌 상태로 첨부됩니다.

수집 항목은 앱을 껐다 켜도 유지됩니다.

## AI(LLM) 설정

설정 → AI에서 제공자를 고르고 "연결 테스트"로 확인하세요.

| 제공자 | 기본 주소 | 비고 |
|---|---|---|
| Ollama (로컬) | `http://localhost:11434` | `ollama pull llama3.1` 등으로 모델 설치 후 모델 이름 입력 |
| OpenAI 호환 (로컬/기타) | `http://localhost:1234/v1` | LM Studio, vLLM, llama.cpp server, OpenRouter, Groq 등 |
| OpenAI API | `https://api.openai.com/v1` | API 키 필요 |
| Anthropic Claude API | `https://api.anthropic.com` | API 키 필요 |
| Google Gemini API | `https://generativelanguage.googleapis.com/v1beta` | API 키 필요 |

- 모델 이름은 자유롭게 바꿀 수 있습니다 (기본값은 예시).
- API 키 칸을 비우면 환경변수 `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`를 사용합니다.
- 수집량이 "한 번에 보낼 최대 글자 수"를 넘으면 자동으로 나눠 읽은 뒤 하나의 문서로 합칩니다. 로컬 모델의 컨텍스트가 작다면 이 값을 줄이세요 (예: 8000).
- "추가 지시사항"에 문서 스타일을 적어두면 매번 반영됩니다.

## 단축키 형식

`<ctrl>`, `<alt>`, `<shift>`, `<cmd>`(Mac Command / Win 키) + 일반 키를 `+`로 연결합니다.
예: `<ctrl>+<alt>+c`, `<ctrl>+<shift>+<space>`, `<cmd>+<shift>+e`, `<f9>`

## macOS 권한

처음 실행 시 **시스템 설정 → 개인정보 보호 및 보안**에서 앱을 실행한 프로그램(터미널, iTerm, VS Code 등)에
- **손쉬운 사용(Accessibility)** — 복사 키 입력 전송
- **입력 모니터링(Input Monitoring)** — 전역 단축키 감지

권한을 허용한 뒤 앱을 다시 실행하세요. (클립보드 감지 모드는 권한이 필요 없습니다.)
Mac에서 Option 조합(예: Option+C → ç)은 인식이 불안정하니 Cmd/Ctrl 조합을 권장합니다.

## 저장 위치

- 설정/수집 항목: Windows `%APPDATA%\DragPaper`, macOS `~/Library/Application Support/DragPaper`
- API 키는 위 설정 파일(config.json)에 평문으로 저장됩니다. 공용 PC라면 환경변수 사용을 권장합니다.

## 알려진 제한

- 단축키 수집은 선택 영역을 `Ctrl/Cmd+C`로 복사하는 방식이라, 복사를 막아둔 웹페이지/앱에서는 수집되지 않습니다.
- 클립보드에 이미지가 있던 상태에서 단축키 수집을 하면 이미지는 복원되지 않습니다 (텍스트만 복원).

## 프로젝트 구조

```
app.py            GUI (tkinter)
collector.py      단축키 수집 / 클립보드 감지
llm.py            LLM 제공자별 호출, 프롬프트, 긴 자료 분할 정리
config.py         설정·수집 항목 저장
tests/            단위 테스트 (pytest)
run_windows.bat   Windows 실행 스크립트
run_mac.command   macOS 실행 스크립트
```

## 개발

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

자세한 내용은 [CONTRIBUTING.md](CONTRIBUTING.md), 변경 이력은 [CHANGELOG.md](CHANGELOG.md)를 참고하세요.

## 라이선스

[MIT](LICENSE)
