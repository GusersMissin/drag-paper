"""llm.py 단위 테스트 — 실제 네트워크 없이 requests.post 를 가짜로 바꿔 검증."""
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import llm  # noqa: E402

RESPONSES = {
    "openai": {"choices": [{"message": {"content": "# 제목\nopenai"}}]},
    "anthropic": {"content": [{"type": "text", "text": "# 제목\nanthropic"}]},
    "gemini": {"candidates": [{"content": {"parts": [{"text": "# 제목\ngemini"}]}}]},
    "ollama": {"message": {"content": "# 제목\nollama"}},
}


class FakeResponse:
    def __init__(self, data, status=200):
        self._data, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self._data


@pytest.fixture
def calls(monkeypatch):
    log = []

    def fake_post(url, headers=None, json=None, timeout=None):
        log.append({"url": url, "headers": headers, "body": json})
        if url.endswith("/chat/completions"):
            return FakeResponse(RESPONSES["openai"])
        if url.endswith("/v1/messages"):
            return FakeResponse(RESPONSES["anthropic"])
        if ":generateContent" in url:
            return FakeResponse(RESPONSES["gemini"])
        if url.endswith("/api/chat"):
            return FakeResponse(RESPONSES["ollama"])
        return FakeResponse({"error": "not found"}, 404)

    monkeypatch.setattr(llm.requests, "post", fake_post)
    return log


def make_cfg(provider, **kw):
    cfg = {
        "provider": provider,
        "base_url": llm.PROVIDERS[provider]["base_url"],
        "api_key": "test-key",
        "model": llm.PROVIDERS[provider]["model"] or "m",
        "temperature": 0.3,
        "max_chars_per_request": 100000,
        "timeout_sec": 10,
        "output_language": "한국어",
        "extra_instructions": "",
    }
    cfg.update(kw)
    return cfg


ITEMS = [{"text": f"조각 {i} " + "가" * 50} for i in range(10)]


@pytest.mark.parametrize("provider,expected,path", [
    ("openai", "openai", "/chat/completions"),
    ("openai_compatible", "openai", "/chat/completions"),
    ("vllm", "openai", "/chat/completions"),
    ("lmstudio", "openai", "/chat/completions"),
    ("anthropic", "anthropic", "/v1/messages"),
    ("gemini", "gemini", ":generateContent"),
    ("ollama", "ollama", "/api/chat"),
])
def test_each_provider(calls, provider, expected, path):
    doc = llm.build_document(make_cfg(provider), ITEMS, "테스트")
    assert doc.endswith(expected)
    assert len(calls) == 1 and path in calls[0]["url"]


def test_auth_headers(calls):
    llm.chat(make_cfg("openai"), "s", "u")
    llm.chat(make_cfg("anthropic"), "s", "u")
    llm.chat(make_cfg("gemini"), "s", "u")
    assert calls[0]["headers"]["Authorization"] == "Bearer test-key"
    assert calls[1]["headers"]["x-api-key"] == "test-key"
    assert calls[2]["headers"]["x-goog-api-key"] == "test-key"


def test_api_key_from_env(calls, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    llm.chat(make_cfg("anthropic", api_key=""), "s", "u")
    assert calls[0]["headers"]["x-api-key"] == "env-key"


def test_missing_key_raises(calls, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm.LLMError):
        llm.chat(make_cfg("gemini", api_key=""), "s", "u")


def test_chunking():
    chunks = llm._chunk([{"text": "x" * 53}] * 10, 200)
    assert [len(c) for c in chunks] == [3, 3, 3, 1]


def test_long_input_map_reduce(calls):
    progress = []
    llm.build_document(make_cfg("ollama", max_chars_per_request=200), ITEMS, "", progress.append)
    n_chunks = len(llm._chunk(ITEMS, 200))
    assert n_chunks > 1
    assert len(calls) == n_chunks + 1  # 부분 노트 + 최종 통합
    assert "통합" in progress[-1]


def test_empty_items():
    with pytest.raises(llm.LLMError):
        llm.build_document(make_cfg("ollama"), [], "")


def test_http_error(monkeypatch):
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: FakeResponse({"error": "bad"}, 401))
    with pytest.raises(llm.LLMError, match="HTTP 401"):
        llm.chat(make_cfg("openai"), "s", "u")


def test_empty_model_raises(calls):
    with pytest.raises(llm.LLMError, match="모델"):
        llm.chat(make_cfg("vllm", model=""), "s", "u")
    assert calls == []


def test_vllm_default_port():
    assert llm.PROVIDERS["vllm"]["base_url"].endswith(":8000/v1")


@pytest.mark.parametrize("provider,payload,url_part,expected", [
    ("vllm", {"data": [{"id": "Qwen/Qwen2.5-7B-Instruct"}]}, "/v1/models", ["Qwen/Qwen2.5-7B-Instruct"]),
    ("ollama", {"models": [{"name": "llama3.1:latest"}, {"name": "gemma2"}]}, "/api/tags",
     ["gemma2", "llama3.1:latest"]),
    ("anthropic", {"data": [{"id": "claude-x"}]}, "/v1/models", ["claude-x"]),
    ("gemini", {"models": [
        {"name": "models/gemini-a", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embed-b", "supportedGenerationMethods": ["embedContent"]}]}, "/models", ["gemini-a"]),
])
def test_list_models(monkeypatch, provider, payload, url_part, expected):
    seen = {}

    def fake_get(url, headers=None, timeout=None):
        seen["url"] = url
        return FakeResponse(payload)

    monkeypatch.setattr(llm.requests, "get", fake_get)
    assert llm.list_models(make_cfg(provider)) == expected
    assert url_part in seen["url"]


def test_connection_error(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(llm.requests, "post", boom)
    with pytest.raises(llm.LLMError, match="연결"):
        llm.chat(make_cfg("ollama"), "s", "u")
