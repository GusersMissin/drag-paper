# 기여 가이드

DragPaper에 관심 가져주셔서 감사합니다!

## 개발 환경

```bash
git clone <이 저장소 주소>
cd drag_paper
python -m venv .venv
# Windows: .venv\Scripts\activate   /  macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python app.py
```

## 테스트

```bash
python -m pytest tests
```

- LLM 테스트는 네트워크를 쓰지 않습니다 (`requests.post`를 가짜로 대체).
- 전역 단축키·클립보드 수집은 실제 데스크톱이 필요해 자동 테스트가 없습니다. 이 부분을 바꿨다면 Windows / macOS에서 직접 확인해 주세요.

## 코드 구조

| 파일 | 역할 |
|---|---|
| `app.py` | tkinter GUI. 백그라운드 스레드 결과는 `queue`로 받아 메인 스레드에서만 UI 갱신 |
| `collector.py` | 단축키 수집(`HotkeyCollector`), 클립보드 감지(`ClipboardWatcher`) |
| `llm.py` | 제공자별 API 호출(`chat`), 프롬프트, 긴 자료 분할 정리(`build_document`) |
| `config.py` | 설정·수집 항목 JSON 저장 |

### 새 LLM 제공자 추가하기
1. `llm.PROVIDERS`에 기본 주소/모델/환경변수 추가
2. `llm.chat()`에 해당 API 요청·응답 처리 추가
3. `tests/test_llm.py`에 테스트 추가

## Pull Request

1. 브랜치를 만들어 작업합니다 (`feat/...`, `fix/...`).
2. 테스트를 통과시키고, 사용자에게 보이는 변경이면 `CHANGELOG.md`의 `[Unreleased]`에 적어주세요.
3. PR 템플릿의 체크리스트를 채워주세요.

## 보안

API 키나 개인 정보가 이슈·PR·로그에 포함되지 않도록 주의해 주세요.
