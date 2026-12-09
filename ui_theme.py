"""테마: Sun Valley(sv-ttk) + 플랫폼별 한글 폰트 + 라이트/다크."""
import tkinter as tk
import tkinter.font as tkfont

import config as C

try:
    import sv_ttk
except ImportError:  # 테마 없이도 동작
    sv_ttk = None

try:
    import darkdetect
except ImportError:
    darkdetect = None

if C.SYSTEM == "Windows":
    FONT_FAMILY, MONO_FAMILY = "Malgun Gothic", "Consolas"
elif C.IS_MAC:
    FONT_FAMILY, MONO_FAMILY = "Apple SD Gothic Neo", "Menlo"
else:
    FONT_FAMILY, MONO_FAMILY = "Noto Sans CJK KR", "DejaVu Sans Mono"

PALETTE = {
    "light": {
        "bg": "#fafafa", "fg": "#1c1c1c", "muted": "#6b6b6b", "field": "#ffffff",
        "border": "#e0e0e0", "accent": "#005fb8", "sel": "#cfe3fa",
        "ok": "#0f7b0f", "warn": "#9d5d00", "err": "#c42b1c",
        "code_bg": "#f0f0f0", "quote": "#5c5c5c", "toast_bg": "#2b2b2b", "toast_fg": "#ffffff",
    },
    "dark": {
        "bg": "#1c1c1c", "fg": "#fafafa", "muted": "#a0a0a0", "field": "#2b2b2b",
        "border": "#3a3a3a", "accent": "#57c8ff", "sel": "#264f78",
        "ok": "#6ccb5f", "warn": "#fce100", "err": "#ff99a4",
        "code_bg": "#2d2d2d", "quote": "#b0b0b0", "toast_bg": "#f3f3f3", "toast_fg": "#1c1c1c",
    },
}


def resolve_mode(mode: str) -> str:
    if mode in ("light", "dark"):
        return mode
    if darkdetect:
        try:
            return "dark" if darkdetect.isDark() else "light"
        except Exception:  # noqa: BLE001
            pass
    return "light"


class Theme:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.mode = "light"
        self.c = PALETTE["light"]
        self._text_widgets = []
        self._listeners = []
        # sv-ttk 는 스타일이 바뀔 때마다 tk_setPalette 를 호출해 기존 위젯 색을 고정값으로 덮어쓴다.
        # 호출을 가로채서 원래 동작 뒤에 이 앱의 색을 다시 적용한다.
        try:
            root.tk.eval("auto_load tk_setPalette; "
                         "if {[info commands _dp_origPal] eq {}} {rename tk_setPalette _dp_origPal}")
            root.tk.createcommand("tk_setPalette", self._palette_hook)
        except tk.TclError:
            pass

    def _palette_hook(self, *args):
        self.root.tk.call("_dp_origPal", *args)
        self._reset_fg(self.root)
        for w in list(self._text_widgets):
            self._recolor(w)
        for fn in self._listeners:
            fn()

    def apply(self, mode_setting: str):
        self.mode = resolve_mode(mode_setting)
        self.c = PALETTE[self.mode]
        if sv_ttk:
            sv_ttk.set_theme(self.mode, self.root)
        self._fonts()
        self._styles()
        for w in list(self._text_widgets):
            self._recolor(w)
        for fn in self._listeners:
            fn()

    def _reset_fg(self, w):
        from tkinter import ttk
        for child in w.winfo_children():
            if isinstance(child, ttk.Widget):
                try:
                    child.configure(foreground="")
                except tk.TclError:
                    pass
            self._reset_fg(child)

    def on_change(self, fn):
        self._listeners.append(fn)

    def _fonts(self):
        size = 10
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
            try:
                tkfont.nametofont(name).configure(family=FONT_FAMILY, size=size)
            except tk.TclError:
                pass
        # sv-ttk 전용 폰트도 한글 폰트로 교체
        for name, sz, weight in [
            ("SunValleyCaptionFont", 9, "normal"), ("SunValleyBodyFont", 10, "normal"),
            ("SunValleyBodyStrongFont", 10, "bold"), ("SunValleyBodyLargeFont", 12, "normal"),
            ("SunValleySubtitleFont", 14, "bold"), ("SunValleyTitleFont", 18, "bold"),
        ]:
            try:
                tkfont.nametofont(name).configure(family=FONT_FAMILY, size=sz, weight=weight)
            except tk.TclError:
                pass
        self.font = (FONT_FAMILY, size)
        self.font_bold = (FONT_FAMILY, size, "bold")
        self.font_small = (FONT_FAMILY, 9)
        self.font_title = (FONT_FAMILY, 15, "bold")
        self.font_mono = (MONO_FAMILY, 10)

    def _styles(self):
        from tkinter import ttk
        s = ttk.Style(self.root)
        c = self.c
        s.configure("Title.TLabel", font=self.font_title)
        s.configure("Section.TLabel", font=self.font_bold)
        s.configure("Muted.TLabel", foreground=c["muted"], font=self.font_small)
        s.configure("Hint.TLabel", foreground=c["muted"], font=self.font_small)
        s.configure("Ok.TLabel", foreground=c["ok"], font=self.font_small)
        s.configure("Err.TLabel", foreground=c["err"], font=self.font_small)
        s.configure("StatusOn.TLabel", foreground=c["ok"], font=self.font_bold)
        s.configure("StatusOff.TLabel", foreground=c["warn"], font=self.font_bold)
        s.configure("Chip.TLabel", foreground=c["accent"], background=c["code_bg"], padding=(8, 2),
                    font=self.font_bold)
        line = tkfont.Font(root=self.root, font=self.font).metrics("linespace")
        s.configure("Treeview", rowheight=line + 14, font=self.font)
        s.configure("Treeview.Heading", font=self.font_small)

    def titlebar(self, win):
        """Windows 10/11: 다크 모드일 때 제목 표시줄도 어둡게."""
        if C.SYSTEM != "Windows":
            return
        try:
            import ctypes
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            val = ctypes.c_int(1 if self.mode == "dark" else 0)
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (신/구 버전)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                    break
        except Exception:  # noqa: BLE001
            pass

    def _recolor(self, w):
        c = self.c
        try:
            w.configure(bg=c["field"], fg=c["fg"], insertbackground=c["fg"],
                        selectbackground=c["sel"], selectforeground=c["fg"],
                        highlightbackground=c["border"], highlightcolor=c["accent"])
        except tk.TclError:
            pass

    def style_text(self, w: tk.Text, register=True, mono=False):
        w.configure(relief="flat", borderwidth=0, highlightthickness=1,
                    font=self.font_mono if mono else (FONT_FAMILY, 11), padx=12, pady=10)
        self._recolor(w)
        if register:
            self._text_widgets.append(w)
            w.bind("<Destroy>", lambda e, w=w: self._text_widgets.remove(w) if w in self._text_widgets else None,
                   add="+")
