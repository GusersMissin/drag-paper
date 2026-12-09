"""단축키 표기 변환 테스트."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from collector import pretty_hotkey, validate_hotkey  # noqa: E402


@pytest.mark.parametrize("raw,win,mac", [
    ("<ctrl>+<alt>+c", "Ctrl + Alt + C", "⌃⌥C"),
    ("<cmd>+<shift>+e", "Win + Shift + E", "⌘⇧E"),
    ("<f9>", "F9", "F9"),
    ("<ctrl>+<shift>+<space>", "Ctrl + Shift + Space", "⌃⇧Space"),
])
def test_pretty_hotkey(raw, win, mac):
    assert pretty_hotkey(raw, mac=False) == win
    assert pretty_hotkey(raw, mac=True) == mac


def test_validate_hotkey():
    validate_hotkey("<ctrl>+<alt>+c")
    with pytest.raises(ValueError):
        validate_hotkey("<ctrl>+<nonsense>")
