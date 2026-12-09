"""LLM 호출 (로컬/클라우드) 및 정리 문서 생성."""
import os

import requests

# api: 실제 요청 형식 ("openai" 형식은 OpenAI·vLLM·LM Studio 등이 공유)
PROVIDERS = {
    "ollama": {
        "label": "Ollama",
        "api": "ollama",
        "base_url": "http://localhost:11434",
        "model": "llama3.1",
        "env": None,
        "local": True,
        "hint": "로컬 실행 · ollama pull <모델> 후 사용",
    },
    "vllm": {
        "label": "vLLM",
        "api": "openai",
        "base_url": "http://localhost:8000/v1",
        "model": "",
        "env": None,
        "local": True,
        "hint": "서버: vllm serve <모델> --host 0.0.0.0 · 주소: http://<서버IP>:8000/v1",
    },
    "lmstudio": {
        "label": "LM Studio",
        "api": "openai",
        "base_url": "http://localhost:1234/v1",
        "model": "",
        "env": None,
        "local": True,
        "hint": "LM Studio에서 Local Server 시작 후 사용",
    },
    "openai_compatible": {
        "label": "OpenAI 호환 (기타)",
        "api": "openai",
        "base_url": "http://localhost:8080/v1",
        "model": "",
        "env": None,
        "local": True,
        "hint": "llama.cpp, OpenRouter, Groq 등 /v1 형식 API",
    },
    "openai": {
        "label": "OpenAI",
        "api": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "env": "OPENAI_API_KEY",
        "local": False,
        "hint": "API 키 필요",
    },
    "anthropic": {
        "label": "Claude (Anthropic)",
        "api": "anthropic",
        "base_url": "https://api.anthropic.com",
        "model": "claude-sonnet-5-5",
        "env": "ANTHROPIC_API_KEY",
        "local": False,
        "hint": "API 키 필요",
    },
    "gemini": {
        "label": "Gemini (Google)",
        "api": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-2.0-flash",
        "env": "GEMINI_API_KEY",
        "local": False,
        "hint": "API 키 필요",
    },
}


class LLMError(Exception):
    pass


def profile_label(p: dict) -> str:
    """프로필 표시 이름: 직접 지은 이름, 없으면 '종류 · 모델'."""
    if (p.get("name") or "").strip():
        return p["name"].strip()
    kind = PROVIDERS.get(p.get("provider"), {}).get("label", p.get("provider", ""))
    return f"{kind} · {p.get('model') or '모델 미설정'}"


def _api_key(cfg):
    key = (cfg.get("api_key") or "").strip()
    env = PROVIDERS.get(cfg["provider"], {}).get("env")
    if not key and env:
        key = os.environ.get(env, "")
    return key


def _post(url, headers, body, timeout):
    try:
        r = requests.post(url, headers=headers, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise LLMError(f"서버에 연결할 수 없습니다: {e}") from e
    if r.status_code >= 400:
        raise LLMError(f"HTTP {r.status_code}: {r.text[:800]}")
    try:
        return r.json()
    except ValueError as e:
        raise LLMError(f"응답을 해석할 수 없습니다: {r.text[:500]}") from e


def _api(cfg):
    p = PROVIDERS.get(cfg["provider"])
    if not p:
        raise LLMError(f"알 수 없는 제공자: {cfg['provider']}")
    return p["api"]


def _get(url, headers, timeout=15):
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        raise LLMError(f"서버에 연결할 수 없습니다: {e}") from e
    if r.status_code >= 400:
        raise LLMError(f"HTTP {r.status_code}: {r.text[:500]}")
    try:
        return r.json()
    except ValueError as e:
        raise LLMError(f"응답을 해석할 수 없습니다: {r.text[:300]}") from e


def list_models(cfg: dict) -> list:
    """서버/API에서 사용 가능한 모델 이름 목록을 가져온다."""
    api = _api(cfg)
    base = cfg["base_url"].rstrip("/")
    key = _api_key(cfg)
    try:
        if api == "openai":
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            names = [m["id"] for m in _get(f"{base}/models", headers)["data"]]
        elif api == "ollama":
            names = [m["name"] for m in _get(f"{base}/api/tags", {})["models"]]
        elif api == "anthropic":
            data = _get(f"{base}/v1/models?limit=100", {"x-api-key": key, "anthropic-version": "2023-06-01"})
            names = [m["id"] for m in data["data"]]
        else:  # gemini
            data = _get(f"{base}/models?pageSize=200", {"x-goog-api-key": key})
            names = [m["name"].removeprefix("models/") for m in data.get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
    except (KeyError, TypeError) as e:
        raise LLMError("모델 목록 형식을 해석할 수 없습니다.") from e
    return sorted(set(names))


def chat(cfg: dict, system: str, user: str) -> str:
    api = _api(cfg)
    base = cfg["base_url"].rstrip("/")
    model = (cfg.get("model") or "").strip()
    if not model:
        raise LLMError("모델 이름이 비어 있습니다. 설정에서 모델을 선택하세요.")
    temp = float(cfg.get("temperature", 0.3))
    timeout = int(cfg.get("timeout_sec", 600))
    key = _api_key(cfg)

    if api == "openai":
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        data = _post(f"{base}/chat/completions", headers, {
            "model": model,
            "temperature": temp,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, timeout)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"예상치 못한 응답: {str(data)[:500]}") from e

    if api == "anthropic":
        if not key:
            raise LLMError("Anthropic API 키가 필요합니다.")
        data = _post(f"{base}/v1/messages", {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }, {
            "model": model,
            "max_tokens": 8192,
            "temperature": temp,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }, timeout)
        try:
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError) as e:
            raise LLMError(f"예상치 못한 응답: {str(data)[:500]}") from e

    if api == "gemini":
        if not key:
            raise LLMError("Gemini API 키가 필요합니다.")
        data = _post(f"{base}/models/{model}:generateContent", {
            "x-goog-api-key": key,
            "Content-Type": "application/json",
        }, {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temp},
        }, timeout)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"예상치 못한 응답: {str(data)[:500]}") from e

    if api == "ollama":
        data = _post(f"{base}/api/chat", {"Content-Type": "application/json"}, {
            "model": model,
            "stream": False,
            "options": {"temperature": temp},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, timeout)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as e:
            raise LLMError(f"예상치 못한 응답: {str(data)[:500]}") from e

    raise LLMError(f"알 수 없는 API 형식: {api}")


# ---------------------------------------------------------------- prompts
def _system_prompt(cfg: dict) -> str:
    lang = cfg.get("output_language") or "한국어"
    extra = (cfg.get("extra_instructions") or "").strip()
    s = f"""당신은 흩어진 자료를 읽기 쉬운 학습/정리 문서로 재구성하는 전문 편집자입니다.
사용자가 여러 곳에서 드래그해서 모은 텍스트 조각들이 주어집니다. 조각들은 순서가 뒤섞이거나 중복되거나 문맥이 끊겨 있을 수 있습니다.

목표: 처음 보는 사람도 이해할 수 있도록 내용을 주제별로 묶고, 논리적인 흐름으로 다시 정리한 Markdown 문서를 작성합니다.

규칙:
- 반드시 {lang}로 작성합니다. (원문 전문용어는 괄호 안에 병기 가능)
- 자료에 있는 내용을 중심으로 정리하고, 사실을 지어내지 않습니다.
- 이해를 돕기 위한 배경 설명이나 예시를 덧붙일 때는 "💡 보충:" 으로 표시해 원문 내용과 구분합니다.
- 중복된 내용은 합치고, 서로 충돌하는 내용은 그렇다고 명시합니다.
- 어려운 개념은 쉬운 말로 풀어 설명합니다.

문서 구성 (내용에 맞게 조정 가능):
# (내용을 대표하는 제목)
## 한눈에 보기 — 핵심 요약 3~5줄
## 핵심 개념 — 중요한 개념/용어를 쉬운 말로 설명
## 상세 정리 — 주제별 소제목(###)으로 나눠 논리적 순서로 설명, 필요하면 표·목록 활용
## 용어 정리 — (필요한 경우) 용어 | 뜻 표
## 더 생각해볼 점 — 자료에서 비어 있거나 더 알아보면 좋을 부분

Markdown 문서 본문만 출력하고, 앞뒤에 다른 말을 붙이지 마세요."""
    if extra:
        s += f"\n\n추가 지시사항:\n{extra}"
    return s


def _format_items(items, start=1):
    blocks = []
    for i, it in enumerate(items, start):
        blocks.append(f"--- 조각 {i} ---\n{it['text'].strip()}")
    return "\n\n".join(blocks)


def _chunk(items, max_chars):
    chunks, cur, size = [], [], 0
    for it in items:
        n = len(it["text"])
        if cur and size + n > max_chars:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        chunks.append(cur)
    return chunks


def build_document(cfg: dict, items: list, request: str = "", progress=lambda msg: None) -> str:
    if not items:
        raise LLMError("수집된 내용이 없습니다.")
    system = _system_prompt(cfg)
    req = f"\n\n사용자 요청/문서 주제: {request.strip()}" if request.strip() else ""
    max_chars = int(cfg.get("max_chars_per_request", 40000))
    chunks = _chunk(items, max_chars)

    if len(chunks) == 1:
        progress("AI가 문서를 정리하는 중…")
        return chat(cfg, system, f"다음은 수집한 텍스트 조각들입니다.{req}\n\n{_format_items(items)}").strip()

    # 내용이 길면: 부분별 노트 작성 → 최종 문서로 통합
    lang = cfg.get("output_language") or "한국어"
    notes_system = (f"당신은 자료를 꼼꼼히 요약하는 연구 보조입니다. 주어진 텍스트 조각들의 핵심 정보, 개념, 수치, 예시를 "
                    f"빠짐없이 {lang}로 구조화된 노트(Markdown 목록)로 정리하세요. 내용을 지어내지 마세요.")
    notes, idx = [], 1
    for n, ch in enumerate(chunks, 1):
        progress(f"긴 자료를 나눠 읽는 중… ({n}/{len(chunks)})")
        notes.append(chat(cfg, notes_system, _format_items(ch, idx)).strip())
        idx += len(ch)
    progress("부분 노트를 하나의 문서로 통합하는 중…")
    merged = "\n\n".join(f"--- 부분 노트 {i} ---\n{t}" for i, t in enumerate(notes, 1))
    return chat(cfg, system, f"다음은 수집한 자료를 부분별로 정리한 노트입니다. 이를 하나의 문서로 통합하세요.{req}\n\n{merged}").strip()


def test_connection(cfg: dict) -> str:
    return chat(cfg, "You are a helpful assistant.", "Reply with exactly: OK").strip()
