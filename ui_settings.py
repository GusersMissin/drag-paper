"""설정 창."""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import llm
from collector import HotkeyRecorder, pretty_hotkey, validate_hotkey

LANGS = ["한국어", "English", "日本語", "中文"]
THEMES = [("system", "시스템"), ("light", "라이트"), ("dark", "다크")]


class SettingsWindow(tk.Toplevel):
    def __init__(self, app, tab=None):
        super().__init__(app.root)
        self.app = app
        self.theme = app.theme
        self.recorder = None
        self.title("설정")
        self.transient(app.root)
        self.resizable(False, False)
        self.theme.titlebar(self)
        cfg = app.cfg
        self.v = {
            "capture_mode": tk.StringVar(value=cfg["capture_mode"]),
            "hotkey": tk.StringVar(value=cfg["hotkey"]),
            "restore_clipboard": tk.BooleanVar(value=cfg.get("restore_clipboard", True)),
            "ignore_duplicates": tk.BooleanVar(value=cfg.get("ignore_duplicates", True)),
            "show_toast": tk.BooleanVar(value=cfg.get("show_toast", True)),
            "provider": tk.StringVar(value=cfg["provider"]),
            "base_url": tk.StringVar(value=cfg["base_url"]),
            "api_key": tk.StringVar(value=cfg["api_key"]),
            "model": tk.StringVar(value=cfg["model"]),
            "temperature": tk.StringVar(value=str(cfg["temperature"])),
            "max_chars_per_request": tk.StringVar(value=str(cfg["max_chars_per_request"])),
            "timeout_sec": tk.StringVar(value=str(cfg.get("timeout_sec", 600))),
            "output_language": tk.StringVar(value=cfg["output_language"]),
            "output_dir": tk.StringVar(value=cfg["output_dir"]),
            "theme": tk.StringVar(value=cfg.get("theme", "system")),
        }

        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)
        nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True)
        nb.add(self._tab_collect(nb), text="  수집  ")
        nb.add(self._tab_ai(nb), text="  AI 모델  ")
        nb.add(self._tab_doc(nb), text="  문서 · 화면  ")
        if tab == "ai":
            nb.select(1)

        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(14, 0))
        ttk.Button(bar, text="저장", style="Accent.TButton", width=10, command=self._save).pack(side="right")
        ttk.Button(bar, text="취소", width=8, command=self.destroy).pack(side="right", padx=8)

        self._mode_changed()
        self._provider_ui()
        self.bind("<Escape>", lambda e: self.destroy() if not self.recorder else None)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.grab_set()
        self._center()

    def _center(self):
        self.update_idletasks()
        r = self.app.root
        x = r.winfo_rootx() + (r.winfo_width() - self.winfo_width()) // 2
        y = r.winfo_rooty() + (r.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _frame(nb):
        f = ttk.Frame(nb, padding=(18, 14))
        f.columnconfigure(1, weight=1)
        return f

    @staticmethod
    def _section(f, row, text):
        ttk.Label(f, text=text, style="Section.TLabel").grid(row=row, column=0, columnspan=3, sticky="w",
                                                             pady=(12 if row else 0, 6))

    @staticmethod
    def _row(f, row, label, widget, hint=None):
        ttk.Label(f, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=4)
        widget.grid(row=row, column=1, sticky="we", pady=4)
        if hint:
            ttk.Label(f, text=hint, style="Hint.TLabel").grid(row=row, column=2, sticky="w", padx=(8, 0))

    # ---------------------------------------------------------------- tabs
    def _tab_collect(self, nb):
        f = self._frame(nb)
        self._section(f, 0, "수집 방식")
        for r, (val, title, desc) in enumerate([
            ("hotkey", "드래그 + 단축키", "드래그한 뒤 단축키를 누르면 수집"),
            ("clipboard", "복사 감지", "Ctrl/Cmd + C 할 때마다 자동 수집"),
        ], start=1):
            ttk.Radiobutton(f, text=title, value=val, variable=self.v["capture_mode"],
                            command=self._mode_changed).grid(row=r, column=0, sticky="w")
            ttk.Label(f, text=desc, style="Hint.TLabel").grid(row=r, column=1, columnspan=2, sticky="w",
                                                              padx=(16, 0))

        self._section(f, 3, "단축키")
        hk = ttk.Frame(f)
        hk.grid(row=4, column=0, columnspan=3, sticky="w")
        self.hotkey_label = ttk.Label(hk, text=pretty_hotkey(self.v["hotkey"].get()), style="Chip.TLabel",
                                      font=(self.theme.font[0], 13, "bold"))
        self.hotkey_label.pack(side="left", padx=(2, 14))
        self.hotkey_btn = ttk.Button(hk, text="변경", width=8, command=self._record)
        self.hotkey_btn.pack(side="left")
        self.hotkey_hint = ttk.Label(f, text="", style="Hint.TLabel")
        self.hotkey_hint.grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))

        self._section(f, 6, "옵션")
        for r, (key, text) in enumerate([
            ("restore_clipboard", "단축키 수집 후 클립보드 원래대로"),
            ("ignore_duplicates", "중복 내용 무시"),
            ("show_toast", "수집 알림 표시"),
        ], start=7):
            ttk.Checkbutton(f, text=text, variable=self.v[key], style="Switch.TCheckbutton").grid(
                row=r, column=0, columnspan=3, sticky="w", pady=2)
        return f

    def _tab_ai(self, nb):
        f = self._frame(nb)
        self._section(f, 0, "제공자")
        self.label_to_key = {p["label"]: k for k, p in llm.PROVIDERS.items()}
        self.provider_label = tk.StringVar(value=llm.PROVIDERS.get(self.v["provider"].get(), {}).get("label", ""))
        cb = ttk.Combobox(f, textvariable=self.provider_label, values=list(self.label_to_key),
                          state="readonly", width=34)
        cb.bind("<<ComboboxSelected>>", self._provider_changed)
        self._row(f, 1, "종류", cb)
        self.provider_hint = ttk.Label(f, text="", style="Hint.TLabel", wraplength=430, justify="left")
        self.provider_hint.grid(row=2, column=1, columnspan=2, sticky="w", pady=(0, 4))

        self._row(f, 3, "주소", ttk.Entry(f, textvariable=self.v["base_url"], width=40))
        self.key_entry = ttk.Entry(f, textvariable=self.v["api_key"], show="•", width=40)
        self._row(f, 4, "API 키", self.key_entry)
        self.key_hint = ttk.Label(f, text="", style="Hint.TLabel")
        self.key_hint.grid(row=5, column=1, sticky="w")

        mf = ttk.Frame(f)
        self.model_cb = ttk.Combobox(mf, textvariable=self.v["model"], width=30)
        self.model_cb.pack(side="left", fill="x", expand=True)
        self.models_btn = ttk.Button(mf, text="목록 불러오기", command=self._load_models)
        self.models_btn.pack(side="left", padx=(6, 0))
        self._row(f, 6, "모델", mf)
        self.model_status = ttk.Label(f, text="", style="Hint.TLabel")
        self.model_status.grid(row=7, column=1, columnspan=2, sticky="w")

        self._section(f, 8, "고급")
        adv = ttk.Frame(f)
        adv.grid(row=9, column=0, columnspan=3, sticky="w")
        for label, key, w in [("Temperature", "temperature", 6), ("분할 기준(자)", "max_chars_per_request", 8),
                              ("대기 시간(초)", "timeout_sec", 6)]:
            ttk.Label(adv, text=label).pack(side="left")
            ttk.Entry(adv, textvariable=self.v[key], width=w).pack(side="left", padx=(6, 16))
        ttk.Label(f, text="분할 기준: 이보다 길면 나눠 읽고 합칩니다. 작은 로컬 모델은 8000 정도 권장",
                  style="Hint.TLabel").grid(row=10, column=0, columnspan=3, sticky="w", pady=(4, 0))

        tf = ttk.Frame(f)
        tf.grid(row=11, column=0, columnspan=3, sticky="w", pady=(14, 0))
        self.test_btn = ttk.Button(tf, text="연결 테스트", command=self._test)
        self.test_btn.pack(side="left")
        self.test_status = ttk.Label(tf, text="", style="Hint.TLabel", wraplength=380)
        self.test_status.pack(side="left", padx=10)
        return f

    def _tab_doc(self, nb):
        f = self._frame(nb)
        self._section(f, 0, "문서")
        self._row(f, 1, "출력 언어", ttk.Combobox(f, textvariable=self.v["output_language"], values=LANGS, width=14))
        df = ttk.Frame(f)
        ttk.Entry(df, textvariable=self.v["output_dir"], width=34).pack(side="left", fill="x", expand=True)
        ttk.Button(df, text="찾기", command=self._browse).pack(side="left", padx=(6, 0))
        self._row(f, 2, "저장 폴더", df)
        ttk.Label(f, text="추가 요청").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        self.extra = tk.Text(f, height=4, width=44, wrap="word")
        self.theme.style_text(self.extra)
        self.extra.configure(font=self.theme.font, padx=8, pady=6)
        self.extra.insert("1.0", self.app.cfg.get("extra_instructions", ""))
        self.extra.grid(row=3, column=1, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Label(f, text="매번 반영할 요청 · 예: 시험 대비용으로, 예시를 많이", style="Hint.TLabel").grid(
            row=4, column=1, columnspan=2, sticky="w", pady=(4, 0))

        self._section(f, 5, "화면")
        tf = ttk.Frame(f)
        tf.grid(row=6, column=0, columnspan=3, sticky="w")
        for val, text in THEMES:
            ttk.Radiobutton(tf, text=text, value=val, variable=self.v["theme"]).pack(side="left", padx=(0, 14))
        return f

    # ------------------------------------------------------------- hotkey
    def _mode_changed(self):
        on = self.v["capture_mode"].get() == "hotkey"
        self.hotkey_btn.configure(state="normal" if on else "disabled")
        self.hotkey_hint.configure(text="" if on else "복사 감지 모드에서는 단축키를 쓰지 않습니다")

    def _record(self):
        if self.recorder:
            return
        self.app.pause_collector()
        self.hotkey_label.configure(text="키를 누르세요…")
        self.hotkey_hint.configure(text="보조키(Ctrl·Alt·Shift·Cmd)와 함께 누르세요 · Esc 취소")
        self.hotkey_btn.configure(state="disabled")
        self.recorder = HotkeyRecorder(lambda hk: self.app.q.put(("call", lambda: self._recorded(hk))))
        self.recorder.start()

    def _recorded(self, hk):
        if self.recorder:
            self.recorder.stop()
            self.recorder = None
        self.app.resume_collector()
        if not self.winfo_exists():
            return
        if hk:
            self.v["hotkey"].set(hk)
        self.hotkey_label.configure(text=pretty_hotkey(self.v["hotkey"].get()))
        self.hotkey_btn.configure(state="normal")
        self.hotkey_hint.configure(text="")

    def _on_destroy(self, e):
        if e.widget is self and self.recorder:
            self.recorder.stop()
            self.recorder = None
            self.app.resume_collector()

    # ----------------------------------------------------------- provider
    def _provider_ui(self):
        p = llm.PROVIDERS.get(self.v["provider"].get(), {})
        self.provider_hint.configure(text=p.get("hint", ""))
        if p.get("local"):
            self.key_hint.configure(text="선택 · 서버에 키를 설정한 경우만 입력")
        else:
            env = p.get("env")
            self.key_hint.configure(text=f"필수 · 비우면 환경변수 {env} 사용" if env else "필수")

    def _provider_changed(self, _e=None):
        old = self.v["provider"].get()
        new = self.label_to_key[self.provider_label.get()]
        od, nd = llm.PROVIDERS.get(old, {}), llm.PROVIDERS[new]
        if self.v["base_url"].get().strip() in ("", od.get("base_url")):
            self.v["base_url"].set(nd["base_url"])
        if self.v["model"].get().strip() in ("", od.get("model")):
            self.v["model"].set(nd["model"])
        self.v["provider"].set(new)
        self.model_cb.configure(values=[])
        self.model_status.configure(text="", style="Hint.TLabel")
        self.test_status.configure(text="", style="Hint.TLabel")
        self._provider_ui()

    def _ai_cfg(self):
        cfg = dict(self.app.cfg)
        for k in ("provider", "base_url", "api_key", "model"):
            cfg[k] = self.v[k].get().strip()
        try:
            cfg["temperature"] = float(self.v["temperature"].get())
            cfg["timeout_sec"] = int(self.v["timeout_sec"].get())
        except ValueError:
            cfg["temperature"], cfg["timeout_sec"] = 0.3, 600
        return cfg

    def _bg(self, fn, done):
        def work():
            try:
                res = ("ok", fn())
            except Exception as e:  # noqa: BLE001
                res = ("err", str(e))
            self.app.q.put(("call", lambda: self.winfo_exists() and done(res)))
        threading.Thread(target=work, daemon=True).start()

    def _load_models(self):
        cfg = self._ai_cfg()
        self.models_btn.configure(state="disabled")
        self.model_status.configure(text="불러오는 중…", style="Hint.TLabel")

        def done(res):
            self.models_btn.configure(state="normal")
            if res[0] == "ok" and res[1]:
                self.model_cb.configure(values=res[1])
                if self.v["model"].get() not in res[1]:
                    self.v["model"].set(res[1][0])
                self.model_status.configure(text=f"✓ 모델 {len(res[1])}개 · 목록에서 선택하세요", style="Ok.TLabel")
            elif res[0] == "ok":
                self.model_status.configure(text="모델이 없습니다", style="Err.TLabel")
            else:
                self.model_status.configure(text="✕ " + res[1][:120], style="Err.TLabel")

        self._bg(lambda: llm.list_models(cfg), done)

    def _test(self):
        cfg = self._ai_cfg()
        self.test_btn.configure(state="disabled")
        self.test_status.configure(text="연결 중…", style="Hint.TLabel")

        def done(res):
            self.test_btn.configure(state="normal")
            if res[0] == "ok":
                self.test_status.configure(text=f"✓ 연결 성공 · 응답: {res[1][:40]}", style="Ok.TLabel")
            else:
                self.test_status.configure(text="✕ " + res[1][:160], style="Err.TLabel")

        self._bg(lambda: llm.test_connection(cfg), done)

    # ---------------------------------------------------------------- save
    def _browse(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.v["output_dir"].get() or str(Path.home()))
        if d:
            self.v["output_dir"].set(d)

    def _save(self):
        cfg = dict(self.app.cfg)
        for k, var in self.v.items():
            val = var.get()
            cfg[k] = val.strip() if isinstance(val, str) else val
        cfg["extra_instructions"] = self.extra.get("1.0", "end-1c")
        try:
            cfg["temperature"] = float(cfg["temperature"])
            cfg["max_chars_per_request"] = max(2000, int(cfg["max_chars_per_request"]))
            cfg["timeout_sec"] = max(10, int(cfg["timeout_sec"]))
        except ValueError:
            self.test_status.configure(text="✕ 고급 설정 값은 숫자여야 합니다", style="Err.TLabel")
            return
        try:
            validate_hotkey(cfg["hotkey"])
        except ValueError:
            self.hotkey_hint.configure(text="✕ 단축키가 올바르지 않습니다. 다시 등록하세요")
            return
        self.app.apply_settings(cfg)
        self.destroy()
