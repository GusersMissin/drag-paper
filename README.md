# DragPaper — 드래그 수집 & AI 정리 문서

![CI](../../actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

드래그하거나 복사한 텍스트를 모아 두었다가, 버튼 한 번으로 AI가 **이해하기 쉬운 정리 문서(Markdown)** 를 만들어 줍니다.
Windows / macOS 지원.

> **📌 안내**
> - **개인적으로 사용하려고 만든 도구**입니다. 자유롭게 사용·수정하셔도 되지만 모든 환경에서의 동작을 보장하지는 않습니다.
> - 코드와 문서는 **AI(Anthropic Claude, Claude Code)를 활용해 작성**되었습니다.

## 주요 기능

- **수집 방식 선택** — 드래그 후 단축키 / 복사할 때마다 자동 수집
- **로컬 LLM · 클라우드 API** — Ollama, vLLM, LM Studio, OpenAI 호환, OpenAI, Claude, Gemini
- **여러 모델 등록 · 교체** — 모델 설정을 추가·삭제해 두고 메인 화면에서 바로 전환
- **읽기 쉬운 문서** — 핵심 요약 · 개념 설명 · 주제별 정리 · 용어집
- **긴 자료 자동 분할** — 나눠 읽고 하나로 통합
- 라이트 / 다크 테마, 드래그로 순서 변경, 자동 저장

## 설치 · 실행

Python 3.10 이상 필요 (macOS는 python.org 설치본 권장)

| OS | 실행 |
|---|---|
| Windows | `run_windows.bat` 더블클릭 |
| macOS | `chmod +x run_mac.command` 후 `run_mac.command` 더블클릭 |

직접 실행:
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python app.py
```

## 사용법

1. **수집** — 텍스트를 드래그하고 단축키 (기본 Windows `Ctrl + Alt + C`, Mac `⌘⇧E`)
2. **정리** — 목록에서 끌어서 순서 변경, 오른쪽에서 바로 수정 (자동 저장)
3. **생성** — 필요하면 주제 입력 후 **정리 문서 만들기** (`Ctrl/⌘ + Enter`)

결과는 `문서/DragPaper` 폴더에 `.md` 파일로 저장됩니다 (원본 자료는 문서 끝에 접혀서 첨부).

| 단축키 | 동작 |
|---|---|
| `Ctrl/⌘ + Enter` | 정리 문서 만들기 |
| `Ctrl/⌘ + ,` | 설정 |
| `Delete` | 선택 항목 삭제 |
| 우클릭 | 이동 · 복사 · 삭제 메뉴 |

## AI 모델 설정

**설정 → AI 모델**에서 모델을 **여러 개 등록**해 두고 골라 쓸 수 있습니다.

1. **추가**(또는 **복제**) → 종류 선택 → **목록 불러오기**로 모델 선택 → **연결 테스트**
2. 이름을 붙여 두면 구분이 쉽습니다 (예: `회사 GPU 서버`, `Claude (긴 문서용)`)
3. 사용할 모델은 메인 화면 **정리 문서 만들기** 옆 선택 상자에서 바로 바꿉니다

| 종류 | 기본 주소 | 메모 |
|---|---|---|
| Ollama | `http://localhost:11434` | `ollama pull <모델>` |
| **vLLM** | `http://localhost:8000/v1` | 아래 참고 |
| LM Studio | `http://localhost:1234/v1` | Local Server 시작 |
| OpenAI 호환 (기타) | `http://localhost:8080/v1` | llama.cpp, OpenRouter, Groq 등 |
| OpenAI / Claude / Gemini | 자동 입력 | API 키 필요 (비우면 환경변수 사용) |

### vLLM 사용하기

1. 서버에서 실행
   ```bash
   vllm serve Qwen/Qwen2.5-7B-Instruct --host 0.0.0.0 --port 8000 --api-key <비밀값>
   ```
2. 앱 설정 (설정 → AI 모델 → **추가**)
   - 종류: **vLLM**
   - 주소: `http://<서버IP>:8000/v1` (같은 PC면 `localhost`)
   - API 키: `--api-key`로 지정한 값 (안 썼으면 비워두기)
   - 모델: **목록 불러오기**로 선택
3. 팁
   - Instruct / Chat 모델을 쓰세요 (base 모델은 오류).
   - 컨텍스트가 작으면 **고급 → 분할 기준**을 줄이세요 (8K 토큰 ≈ 6000~8000자).
   - 인터넷 너머 서버는 SSH 터널(`ssh -L 8000:localhost:8000 user@서버`) 또는 VPN을 권장합니다.

## macOS 권한

**시스템 설정 → 개인정보 보호 및 보안**에서 앱을 실행한 프로그램(터미널 등)에
**손쉬운 사용**, **입력 모니터링**을 허용한 뒤 다시 실행하세요. (복사 감지 모드는 권한 불필요)

## 참고

- 설정·수집 항목 위치: Windows `%APPDATA%\DragPaper`, macOS `~/Library/Application Support/DragPaper`
- API 키는 설정 파일에 평문 저장됩니다. 공용 PC라면 환경변수를 쓰세요.
- 복사를 막은 웹페이지에서는 단축키 수집이 되지 않습니다.
- 클립보드에 있던 이미지는 단축키 수집 후 복원되지 않습니다 (텍스트만 복원).

## 프로젝트 구조

```
app.py            메인 창
ui_settings.py    설정 창
ui_result.py      결과 창
ui_markdown.py    Markdown 렌더링
ui_theme.py       테마 · 폰트
collector.py      단축키 수집 · 클립보드 감지 · 단축키 녹화
llm.py            LLM 호출 · 프롬프트 · 분할 정리
config.py         설정 · 수집 항목 저장
tests/            단위 테스트 (pytest)
```

## 개발

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

변경 이력: [CHANGELOG.md](CHANGELOG.md)

## 라이선스

[MIT](LICENSE)
