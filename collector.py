"""텍스트 수집기: (1) 드래그 후 단축키  (2) 클립보드 복사 감지."""
import threading
import time

import pyperclip
from pynput import keyboard

from config import IS_MAC, SYSTEM

K = keyboard.Key
MODIFIERS = {
    K.ctrl, K.ctrl_l, K.ctrl_r, K.shift, K.shift_l, K.shift_r,
    K.alt, K.alt_l, K.alt_r, K.cmd, K.cmd_l, K.cmd_r,
}
if hasattr(K, "alt_gr"):
    MODIFIERS.add(K.alt_gr)

COPY_MOD = K.cmd if IS_MAC else K.ctrl


def safe_paste() -> str:
    try:
        return pyperclip.paste() or ""
    except Exception:
        return ""


def safe_copy(text: str) -> None:
    try:
        pyperclip.copy(text)
    except Exception:
        pass


def validate_hotkey(hotkey: str) -> None:
    """잘못된 형식이면 ValueError."""
    keyboard.HotKey.parse(hotkey)


class HotkeyCollector:
    """전역 단축키가 눌리면 현재 선택 영역을 복사(Ctrl/Cmd+C)해서 가져온다."""

    def __init__(self, hotkey: str, on_text, on_error, restore_clipboard=True):
        self.hotkey_str = hotkey
        self.on_text = on_text
        self.on_error = on_error
        self.restore_clipboard = restore_clipboard
        self._keys = keyboard.HotKey.parse(hotkey)
        self._hotkey = keyboard.HotKey(self._keys, self._fired)
        self._pressed = set()
        self._injecting = False
        self._busy = False
        self._listener = None
        self._ctrl = keyboard.Controller()

    def start(self):
        self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        if self._listener:
            self._listener.stop()
            self._listener = None

    # --- key handling -------------------------------------------------
    def _normalize(self, key):
        key = self._listener.canonical(key)
        # 윈도우에서 Ctrl 조합 시 char 가 제어문자로 들어오는 경우 대비: vk 로 보정
        if SYSTEM == "Windows" and isinstance(key, keyboard.KeyCode) and key.vk:
            if 0x41 <= key.vk <= 0x5A or 0x30 <= key.vk <= 0x39:
                return keyboard.KeyCode.from_char(chr(key.vk).lower())
        return key

    def _on_press(self, key):
        if self._injecting or self._listener is None:
            return
        self._pressed.add(key)
        self._hotkey.press(self._normalize(key))

    def _on_release(self, key):
        self._pressed.discard(key)
        if self._injecting or self._listener is None:
            return
        self._hotkey.release(self._normalize(key))

    def _fired(self):
        if self._busy:
            return
        self._busy = True
        # 리스너 콜백 안에서 키 입력을 보내면 막힐 수 있으므로 별도 스레드에서 처리
        threading.Thread(target=self._capture, daemon=True).start()

    # --- capture ------------------------------------------------------
    def _capture(self):
        try:
            # 사용자가 단축키의 보조키를 뗄 때까지 잠시 대기 (Ctrl+Alt+C 등이 섞이지 않게)
            deadline = time.time() + 1.0
            while time.time() < deadline and any(k in MODIFIERS for k in self._pressed):
                time.sleep(0.02)

            previous = safe_paste()
            sentinel = f"__dragpaper_{time.time_ns()}__"
            safe_copy(sentinel)

            self._injecting = True
            try:
                for k in list(self._pressed):
                    if k in MODIFIERS:
                        self._ctrl.release(k)
                with self._ctrl.pressed(COPY_MOD):
                    self._ctrl.press("c")
                    self._ctrl.release("c")
                time.sleep(0.05)
            finally:
                self._injecting = False
                self._pressed.clear()
                self._hotkey = keyboard.HotKey(self._keys, self._fired)

            text = ""
            deadline = time.time() + 1.5
            while time.time() < deadline:
                cur = safe_paste()
                if cur != sentinel:
                    text = cur
                    break
                time.sleep(0.05)

            if self.restore_clipboard:
                safe_copy(previous)
            elif not text:
                safe_copy(previous)

            if text.strip():
                self.on_text(text, "hotkey")
            else:
                self.on_error("선택된 텍스트를 가져오지 못했습니다. 텍스트를 드래그한 상태인지 확인하세요.")
        except Exception as e:  # noqa: BLE001
            self.on_error(f"수집 중 오류: {e}")
        finally:
            self._busy = False


class ClipboardWatcher:
    """클립보드 내용이 바뀔 때마다 수집."""

    def __init__(self, on_text, interval=0.5):
        self.on_text = on_text
        self.interval = interval
        self._stop = threading.Event()
        self._ignore = set()
        self._last = safe_paste()
        self._thread = None

    def ignore(self, text: str):
        """앱 자체가 클립보드에 넣는 텍스트는 수집하지 않도록."""
        self._ignore.add(text)

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.wait(self.interval):
            cur = safe_paste()
            if cur and cur != self._last:
                self._last = cur
                if cur in self._ignore:
                    self._ignore.discard(cur)
                    continue
                if cur.strip():
                    self.on_text(cur, "clipboard")
