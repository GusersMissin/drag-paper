"""설정 및 수집 항목 저장/불러오기."""
import json
import os
import platform
from pathlib import Path

APP_NAME = "DragPaper"
SYSTEM = platform.system()  # "Windows" | "Darwin" | "Linux"
IS_MAC = SYSTEM == "Darwin"


def config_dir() -> Path:
    if SYSTEM == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif IS_MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = config_dir() / "config.json"
ITEMS_PATH = config_dir() / "items.json"

# 맥에서는 Option 조합이 특수문자(ç 등)를 만들어 인식이 불안정하므로 Cmd+Shift 조합을 기본값으로 사용
DEFAULT_HOTKEY = "<cmd>+<shift>+e" if IS_MAC else "<ctrl>+<alt>+c"

DEFAULT_CONFIG = {
    # 수집
    "capture_mode": "hotkey",          # "hotkey" | "clipboard"
    "hotkey": DEFAULT_HOTKEY,
    "restore_clipboard": True,         # 단축키 수집 후 원래 클립보드 내용 복원
    "ignore_duplicates": True,
    "min_chars": 2,
    "show_toast": True,
    # LLM
    "provider": "ollama",              # openai | anthropic | gemini | ollama | openai_compatible
    "base_url": "http://localhost:11434",
    "api_key": "",
    "model": "llama3.1",
    "temperature": 0.3,
    "max_chars_per_request": 40000,    # 이보다 길면 나눠서 정리 후 합침
    "timeout_sec": 600,
    # 문서
    "output_language": "한국어",
    "output_dir": str(Path.home() / "Documents" / "DragPaper"),
    "extra_instructions": "",
    # 화면
    "theme": "system",                 # system | light | dark
    "window_geometry": "",
}


def _atomic_write(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass
    return cfg


def save_config(cfg: dict) -> None:
    _atomic_write(CONFIG_PATH, cfg)


def load_items() -> list:
    if ITEMS_PATH.exists():
        try:
            data = json.loads(ITEMS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return []


def save_items(items: list) -> None:
    _atomic_write(ITEMS_PATH, items)
