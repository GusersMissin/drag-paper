"""설정 창."""
import copy
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import config as C
import llm
from collector import HotkeyRecorder, pretty_hotkey, validate_hotkey

LANGS = ["한국어", "English", "日本語", "中文"]
THEMES = [("system", "시스템"), ("light", "라이트"), ("dark", "다크")]
PROFILE_FIELDS = ("name", "provider", "base_url", "api_key", "model",
                  "temperature", "max_chars_per_request", "timeout_sec")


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
            "output_language": tk.StringVar(value=cfg["output_language"]),
            "output_dir": tk.StringVar(value=cfg["output_dir"]),
            "theme": tk.StringVar(value=cfg.get("theme", "system")),
        }
        # 모델 프로필: 저장 전까지는 복사본을 편집
        self.profiles = copy.deepcopy(cfg["profiles"])
        self.active_id = cfg["active_profile"]
        self.cur_id = None
        self.pv = {k: tk.StringVar() for k in PROFILE_FIELDS}

        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)
        self.nb = ttk.Notebook(outer)
        self.nb.pack(fill="both", expand=True)
        self.nb.add(self._tab_collect(self.nb), text="  수집  ")
        self.nb.add(self._tab_ai(self.nb), text="  AI 모델  ")
        self.nb.add(self._tab_doc(self.nb), text="  문서 · 화면  ")
        if tab == "ai":
            self.nb.select(1)

        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(14, 0))
        self.save_status = ttk.Label(bar, text="", style="Err.TLabel")
        self.save_status.pack(side="left")
        ttk.Button(bar, text="저장", style="Accent.TButton", width=10, command=self._save).pack(side="right")
        ttk.Button(bar, text="취소", width=8, command=self.destroy).pack(side="right", padx=8)

        self._mode_changed()
        self._refresh_profiles(select=self.active_id)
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
    def _section(f, row, text, col=0, span=3):
        ttk.Label(f, text=text, style="Section.TLabel").grid(row=row, column=col, columnspan=span, sticky="w",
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
        tab = ttk.Frame(nb, padding=(18, 14))

        # 왼쪽: 등록된 모델 목록
        left = ttk.Frame(tab)
        left.pack(side="left", fill="y", padx=(0, 18))
        ttk.Label(left, text="등록된 모델", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        lf = ttk.Frame(left)
        lf.pack(fill="y", expand=True)
        self.ptree = ttk.Treeview(lf, show="tree", selectmode="browse", height=9)
        self.ptree.column("#0", width=200)
        self.ptree.pack(side="left", fill="y")
        self.ptree.bind("<<TreeviewSelect>>", self._profile_selected)
        self.ptree.bind("<Double-1>", lambda e: self._use_profile())
        pb = ttk.Frame(left)
        pb.pack(fill="x", pady=(8, 0))
        ttk.Button(pb, text="추가", width=5, command=self._add_profile).pack(side="left")
        ttk.Button(pb, text="복제", width=5, command=self._dup_profile).pack(side="left", padx=4)
        ttk.Button(pb, text="삭제", width=5, command=self._del_profile).pack(side="left")
        self.use_btn = ttk.Button(left, text="이 모델 사용", style="Accent.TButton", command=self._use_profile)
        self.use_btn.pack(fill="x", pady=(8, 0))
        ttk.Label(left, text="● 표시 = 사용 중 · 더블클릭으로 선택", style="Hint.TLabel").pack(anchor="w", pady=(6, 0))

        # 오른쪽: 선택한 모델 편집
        f = ttk.Frame(tab)
        f.pack(side="left", fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        self._section(f, 0, "모델 설정")
        name = ttk.Entry(f, textvariable=self.pv["name"], width=36)
        self._row(f, 1, "이름", name)
        self.name_hint = ttk.Label(f, text="비우면 '종류 · 모델'로 표시", style="Hint.TLabel")
        self.name_hint.grid(row=2, column=1, sticky="w")
        self.pv["name"].trace_add("write", lambda *a: self._sync_tree_label())

        self.label_to_key = {p["label"]: k for k, p in llm.PROVIDERS.items()}
        self.provider_label = tk.StringVar()
        cb = ttk.Combobox(f, textvariable=self.provider_label, values=list(self.label_to_key),
                          state="readonly", width=34)
        cb.bind("<<ComboboxSelected>>", self._provider_changed)
        self._row(f, 3, "종류", cb)
        self.provider_hint = ttk.Label(f, text="", style="Hint.TLabel", wraplength=380, justify="left")
        self.provider_hint.grid(row=4, column=1, sticky="w", pady=(0, 4))

        self._row(f, 5, "주소", ttk.Entry(f, textvariable=self.pv["base_url"], width=36))
        self._row(f, 6, "API 키", ttk.Entry(f, textvariable=self.pv["api_key"], show="•", width=36))
        self.key_hint = ttk.Label(f, text="", style="Hint.TLabel")
        self.key_hint.grid(row=7, column=1, sticky="w")

        mf = ttk.Frame(f)
        self.model_cb = ttk.Combobox(mf, textvariable=self.pv["model"], width=24)
        self.model_cb.pack(side="left", fill="x", expand=True)
        self.models_btn = ttk.Button(mf, text="목록 불러오기", command=self._load_models)
        self.models_btn.pack(side="left", padx=(6, 0))
        self._row(f, 8, "모델", mf)
        self.pv["model"].trace_add("write", lambda *a: self._sync_tree_label())
        self.model_status = ttk.Label(f, text="", style="Hint.TLabel")
        self.model_status.grid(row=9, column=1, sticky="w")

        self._section(f, 10, "고급")
        adv = ttk.Frame(f)
        adv.grid(row=11, column=0, columnspan=3, sticky="w")
        for label, key, w in [("Temperature", "temperature", 5), ("분할 기준(자)", "max_chars_per_request", 7),
                              ("대기(초)", "timeout_sec", 5)]:
            ttk.Label(adv, text=label).pack(side="left")
            ttk.Entry(adv, textvariable=self.pv[key], width=w).pack(side="left", padx=(6, 14))
        ttk.Label(f, text="분할 기준: 이보다 길면 나눠 읽고 합침 · 작은 로컬 모델은 8000 권장",
                  style="Hint.TLabel").grid(row=12, column=0, columnspan=3, sticky="w", pady=(4, 0))

        tf = ttk.Frame(f)
        tf.grid(row=13, column=0, columnspan=3, sticky="w", pady=(14, 0))
        self.test_btn = ttk.Button(tf, text="연결 테스트", command=self._test)
        self.test_btn.pack(side="left")
        self.test_status = ttk.Label(tf, text="", style="Hint.TLabel", wraplength=320)
        self.test_status.pack(side="left", padx=10)
        return tab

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

    # ----------------------------------------------------------- profiles
    def _profile(self, pid):
        return next((p for p in self.profiles if p["id"] == pid), None)

    def _tree_text(self, p):
        mark = "●  " if p["id"] == self.active_id else "     "
        return mark + llm.profile_label(p)

    def _refresh_profiles(self, select=None):
        self.ptree.delete(*self.ptree.get_children())
        for p in self.profiles:
            self.ptree.insert("", "end", iid=p["id"], text=self._tree_text(p))
        sel = select if select and self._profile(select) else self.profiles[0]["id"]
        self.ptree.selection_set(sel)
        self.ptree.see(sel)
        self._load_form(sel)

    def _sync_tree_label(self):
        """이름/모델을 입력하는 동안 목록 표시도 함께 갱신."""
        p = self._profile(self.cur_id)
        if not p or self._loading:
            return
        tmp = dict(p, name=self.pv["name"].get(), model=self.pv["model"].get(),
                   provider=self.pv["provider"].get())
        self.ptree.item(p["id"], text=self._tree_text(tmp))

    _loading = False

    def _load_form(self, pid):
        p = self._profile(pid)
        if not p:
            return
        self._loading = True
        self.cur_id = pid
        for k in PROFILE_FIELDS:
            self.pv[k].set(str(p.get(k, "")))
        self.provider_label.set(llm.PROVIDERS.get(p["provider"], {}).get("label", ""))
        self.model_cb.configure(values=[])
        self.model_status.configure(text="", style="Hint.TLabel")
        self.test_status.configure(text="", style="Hint.TLabel")
        self._provider_ui()
        self.use_btn.configure(state="disabled" if pid == self.active_id else "normal",
                               text="사용 중" if pid == self.active_id else "이 모델 사용")
        self._loading = False

    def _commit_form(self):
        """편집 중인 값을 프로필 복사본에 반영 (숫자 검증은 저장 때)."""
        p = self._profile(self.cur_id)
        if not p:
            return
        for k in PROFILE_FIELDS:
            p[k] = self.pv[k].get().strip() if k != "api_key" else self.pv[k].get()

    def _profile_selected(self, _e=None):
        sel = self.ptree.selection()
        if not sel or sel[0] == self.cur_id:
            return
        self._commit_form()
        self._load_form(sel[0])

    def _add_profile(self):
        self._commit_form()
        d = llm.PROVIDERS["ollama"]
        p = C.make_profile(provider="ollama", base_url=d["base_url"], model=d["model"])
        self.profiles.append(p)
        self._refresh_profiles(select=p["id"])

    def _dup_profile(self):
        self._commit_form()
        src = self._profile(self.cur_id)
        p = C.make_profile(**{k: v for k, v in src.items() if k != "id"})
        p["name"] = (llm.profile_label(src) + " 복사")
        self.profiles.insert(self.profiles.index(src) + 1, p)
        self._refresh_profiles(select=p["id"])

    def _del_profile(self):
        if len(self.profiles) <= 1:
            self.test_status.configure(text="✕ 모델은 하나 이상 있어야 합니다", style="Err.TLabel")
            return
        p = self._profile(self.cur_id)
        idx = self.profiles.index(p)
        self.profiles.remove(p)
        if self.active_id == p["id"]:
            self.active_id = self.profiles[0]["id"]
        self.cur_id = None
        self._refresh_profiles(select=self.profiles[min(idx, len(self.profiles) - 1)]["id"])

    def _use_profile(self):
        self._commit_form()
        self.active_id = self.cur_id
        self._refresh_profiles(select=self.cur_id)

    # ----------------------------------------------------------- provider
    def _provider_ui(self):
        p = llm.PROVIDERS.get(self.pv["provider"].get(), {})
        self.provider_hint.configure(text=p.get("hint", ""))
        if p.get("local"):
            self.key_hint.configure(text="선택 · 서버에 키를 설정한 경우만 입력")
        else:
            env = p.get("env")
            self.key_hint.configure(text=f"필수 · 비우면 환경변수 {env} 사용" if env else "필수")

    def _provider_changed(self, _e=None):
        old = self.pv["provider"].get()
        new = self.label_to_key[self.provider_label.get()]
        od, nd = llm.PROVIDERS.get(old, {}), llm.PROVIDERS[new]
        if self.pv["base_url"].get().strip() in ("", od.get("base_url")):
            self.pv["base_url"].set(nd["base_url"])
        if self.pv["model"].get().strip() in ("", od.get("model")):
            self.pv["model"].set(nd["model"])
        self.pv["provider"].set(new)
        self.model_cb.configure(values=[])
        self.model_status.configure(text="", style="Hint.TLabel")
        self.test_status.configure(text="", style="Hint.TLabel")
        self._provider_ui()
        self._sync_tree_label()

    def _form_llm_cfg(self):
        cfg = dict(self.app.cfg)
        for k in ("provider", "base_url", "api_key", "model"):
            cfg[k] = self.pv[k].get().strip()
        try:
            cfg["temperature"] = float(self.pv["temperature"].get())
            cfg["timeout_sec"] = int(self.pv["timeout_sec"].get())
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
        cfg = self._form_llm_cfg()
        self.models_btn.configure(state="disabled")
        self.model_status.configure(text="불러오는 중…", style="Hint.TLabel")

        def done(res):
            self.models_btn.configure(state="normal")
            if res[0] == "ok" and res[1]:
                self.model_cb.configure(values=res[1])
                if self.pv["model"].get() not in res[1]:
                    self.pv["model"].set(res[1][0])
                self.model_status.configure(text=f"✓ 모델 {len(res[1])}개 · 목록에서 선택하세요", style="Ok.TLabel")
            elif res[0] == "ok":
                self.model_status.configure(text="모델이 없습니다", style="Err.TLabel")
            else:
                self.model_status.configure(text="✕ " + res[1][:120], style="Err.TLabel")

        self._bg(lambda: llm.list_models(cfg), done)

    def _test(self):
        cfg = self._form_llm_cfg()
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
        self._commit_form()
        cfg = dict(self.app.cfg)
        for k, var in self.v.items():
            val = var.get()
            cfg[k] = val.strip() if isinstance(val, str) else val
        cfg["extra_instructions"] = self.extra.get("1.0", "end-1c")
        for p in self.profiles:
            try:
                p["temperature"] = float(p["temperature"])
                p["max_chars_per_request"] = max(2000, int(p["max_chars_per_request"]))
                p["timeout_sec"] = max(10, int(p["timeout_sec"]))
            except (ValueError, TypeError):
                self.nb.select(1)
                self.ptree.selection_set(p["id"])
                self.save_status.configure(text=f"✕ '{llm.profile_label(p)}' 고급 값은 숫자여야 합니다")
                return
        try:
            validate_hotkey(cfg["hotkey"])
        except ValueError:
            self.nb.select(0)
            self.save_status.configure(text="✕ 단축키가 올바르지 않습니다. 다시 등록하세요")
            return
        cfg["profiles"] = self.profiles
        cfg["active_profile"] = self.active_id
        self.app.apply_settings(cfg)
        self.destroy()
