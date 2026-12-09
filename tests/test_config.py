"""모델 프로필 설정 테스트."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402
import llm  # noqa: E402


@pytest.fixture
def cfg_path(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(C, "CONFIG_PATH", p)
    return p


def test_fresh_config_has_one_profile(cfg_path):
    cfg = C.load_config()
    assert len(cfg["profiles"]) == 1
    assert cfg["active_profile"] == cfg["profiles"][0]["id"]
    assert "provider" not in cfg  # 모델 값은 프로필 안에만


def test_migrates_legacy_single_model(cfg_path):
    cfg_path.write_text(json.dumps({"provider": "vllm", "base_url": "http://gpu:8000/v1",
                                    "model": "Qwen", "api_key": "k", "theme": "dark"}), encoding="utf-8")
    cfg = C.load_config()
    p = cfg["profiles"][0]
    assert (p["provider"], p["base_url"], p["model"], p["api_key"]) == ("vllm", "http://gpu:8000/v1", "Qwen", "k")
    assert p["timeout_sec"] == 600  # 없던 값은 기본값
    assert cfg["theme"] == "dark"
    assert "provider" not in cfg and "model" not in cfg


def test_invalid_active_falls_back_to_first(cfg_path):
    a, b = C.make_profile(model="a"), C.make_profile(model="b")
    cfg_path.write_text(json.dumps({"profiles": [a, b], "active_profile": "gone"}), encoding="utf-8")
    assert C.load_config()["active_profile"] == a["id"]


def test_roundtrip_and_switch(cfg_path):
    cfg = C.load_config()
    second = C.make_profile(provider="openai", model="gpt-x", name="업무용")
    cfg["profiles"].append(second)
    cfg["active_profile"] = second["id"]
    C.save_config(cfg)
    again = C.load_config()
    assert len(again["profiles"]) == 2
    assert C.active_profile(again)["model"] == "gpt-x"


def test_llm_config_merges_active_profile(cfg_path):
    cfg = C.load_config()
    p = C.make_profile(provider="vllm", base_url="http://x:8000/v1", model="m1", temperature=0.7)
    cfg["profiles"].append(p)
    cfg["active_profile"] = p["id"]
    out = C.llm_config(cfg)
    assert (out["provider"], out["base_url"], out["model"], out["temperature"]) == \
           ("vllm", "http://x:8000/v1", "m1", 0.7)
    assert out["output_language"] == cfg["output_language"]  # 공통 설정 유지
    assert "profiles" not in out


def test_profile_label():
    assert llm.profile_label({"name": "  내 서버 ", "provider": "vllm", "model": "m"}) == "내 서버"
    assert llm.profile_label({"name": "", "provider": "vllm", "model": "Qwen"}) == "vLLM · Qwen"
    assert llm.profile_label({"name": "", "provider": "vllm", "model": ""}) == "vLLM · 모델 미설정"
