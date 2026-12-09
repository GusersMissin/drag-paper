"""DragPaper — 드래그/복사한 텍스트를 모아 AI로 정리 문서를 만드는 데스크톱 앱."""
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import config as C
import llm
from collector import ClipboardWatcher, HotkeyCollector, safe_copy, safe_paste, validate_hotkey


def open_path(path):
    path = str(path)
    try:
        if C.SYSTEM == "Windows":
            os.startfile(path)  # noqa: S606
        elif C.IS_MAC:
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:  # noqa: BLE001
        messagebox.showerror("열기 실패", str(e))


def preview(text, n=70):
    t = " ".join(text.split())
    return t if len(t) <= n else t[: n - 1] + "…"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = C.load_config()
        self.items = C.load_items()
        self.q = queue.Queue()
        self.collector = None
        self.watcher = None
        self.collecting = True
        self.generating = False

        root.title("DragPaper — 드래그 수집 & AI 정리")
        root.geometry("900x600")
        root.minsize(700, 450)
        self._build_ui()
        self._refresh_list()
        self._start_collector()
        root.after(100, self._poll)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ================================================================ UI
    def _build_ui(self):
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(fill="x")
        self.status_var = tk.StringVar()
        ttk.Label(top, textvariable=self.status_var, font=("", 10, "bold")).pack(side="left")
        ttk.Button(top, text="⚙ 설정", command=self._open_settings).pack(side="right")
        self.toggle_btn = ttk.Button(top, text="⏸ 수집 일시정지", command=self._toggle_collect)
        self.toggle_btn.pack(side="right", padx=6)

        pane = ttk.PanedWindow(self.root, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=10)

        left = ttk.Frame(pane)
        self.count_var = tk.StringVar()
        ttk.Label(left, textvariable=self.count_var).pack(anchor="w")
        lf = ttk.Frame(left)
        lf.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(lf, activestyle="none", selectmode="extended")
        sb = ttk.Scrollbar(lf, command=self.listbox.yview)
        self.listbox.config(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show_selected())
        self.listbox.bind("<Delete>", lambda e: self._delete_selected())

        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=4)
        ttk.Button(btns, text="▲", width=3, command=lambda: self._move(-1)).pack(side="left")
        ttk.Button(btns, text="▼", width=3, command=lambda: self._move(1)).pack(side="left")
        ttk.Button(btns, text="선택 삭제", command=self._delete_selected).pack(side="left", padx=4)
        ttk.Button(btns, text="클립보드에서 추가", command=self._add_from_clipboard).pack(side="left")
        ttk.Button(btns, text="모두 지우기", command=self._clear_all).pack(side="right")
        pane.add(left, weight=1)

        right = ttk.Frame(pane)
        ttk.Label(right, text="선택한 항목 내용 (수정 가능)").pack(anchor="w")
        self.detail = tk.Text(right, wrap="word", undo=True)
        self.detail.pack(fill="both", expand=True)
        rb = ttk.Frame(right)
        rb.pack(fill="x", pady=4)
        ttk.Button(rb, text="수정 저장", command=self._save_detail).pack(side="right")
        ttk.Button(rb, text="새 항목으로 추가", command=self._add_detail_as_new).pack(side="right", padx=4)
        pane.add(right, weight=2)

        bottom = ttk.Frame(self.root, padding=(10, 6))
        bottom.pack(fill="x")
        ttk.Label(bottom, text="문서 주제 / 추가 요청 (선택):").pack(side="left")
        self.request_var = tk.StringVar()
        ttk.Entry(bottom, textvariable=self.request_var).pack(side="left", fill="x", expand=True, padx=6)
        self.gen_btn = ttk.Button(bottom, text="📄 정리 문서 만들기", command=self._generate)
        self.gen_btn.pack(side="right")

        self.progress_var = tk.StringVar()
        ttk.Label(self.root, textvariable=self.progress_var, foreground="#555", padding=(10, 0, 10, 6)).pack(anchor="w")

    def _update_status(self):
        if not self.collecting:
            s = "⏸ 수집 일시정지됨"
        elif self.cfg["capture_mode"] == "hotkey":
            s = f"● 수집 중 — 텍스트를 드래그하고 {self.cfg['hotkey']} 를 누르세요"
        else:
            s = "● 수집 중 — 텍스트를 복사(Ctrl/Cmd+C)하면 자동으로 모입니다"
        p = llm.PROVIDERS.get(self.cfg["provider"], {}).get("label", self.cfg["provider"])
        self.status_var.set(f"{s}    |    AI: {p} · {self.cfg['model']}")
        self.toggle_btn.config(text="⏸ 수집 일시정지" if self.collecting else "▶ 수집 시작")

    def _refresh_list(self, select=None):
        self.listbox.delete(0, "end")
        for i, it in enumerate(self.items, 1):
            self.listbox.insert("end", f"{i}. {preview(it['text'])}")
        total = sum(len(it["text"]) for it in self.items)
        self.count_var.set(f"수집된 항목: {len(self.items)}개 ({total:,}자)")
        if select is not None and 0 <= select < len(self.items):
            self.listbox.selection_set(select)
            self.listbox.see(select)
        self._show_selected()
        self._update_status()

    def _selected(self):
        return list(self.listbox.curselection())

    def _show_selected(self):
        sel = self._selected()
        self.detail.delete("1.0", "end")
        if len(sel) == 1:
            it = self.items[sel[0]]
            self.detail.insert("1.0", it["text"])

    # ======================================================== collecting
    def _start_collector(self):
        self._stop_collector()
        if not self.collecting:
            return
        if self.cfg["capture_mode"] == "hotkey":
            try:
                self.collector = HotkeyCollector(
                    self.cfg["hotkey"],
                    on_text=lambda t, s: self.q.put(("item", t, s)),
                    on_error=lambda m: self.q.put(("toast", m)),
                    restore_clipboard=self.cfg.get("restore_clipboard", True),
                )
                self.collector.start()
            except Exception as e:  # noqa: BLE001
                self.collector = None
                messagebox.showerror("단축키 오류", f"단축키를 등록할 수 없습니다: {e}\n설정에서 단축키를 확인하세요.")
        else:
            self.watcher = ClipboardWatcher(on_text=lambda t, s: self.q.put(("item", t, s)))
            self.watcher.start()
        self._update_status()

    def _stop_collector(self):
        if self.collector:
            self.collector.stop()
            self.collector = None
        if self.watcher:
            self.watcher.stop()
            self.watcher = None

    def _toggle_collect(self):
        self.collecting = not self.collecting
        if self.collecting:
            self._start_collector()
        else:
            self._stop_collector()
        self._update_status()

    def _add_item(self, text, source="manual"):
        text = text.strip("\r\n")
        if len(text.strip()) < int(self.cfg.get("min_chars", 1)):
            return False
        if self.cfg.get("ignore_duplicates", True) and any(it["text"] == text for it in self.items):
            self._toast("이미 수집된 내용입니다")
            return False
        self.items.append({"text": text, "source": source, "time": datetime.now().isoformat(timespec="seconds")})
        C.save_items(self.items)
        self._refresh_list(select=len(self.items) - 1)
        self._toast(f"✓ 수집됨 ({len(self.items)}개) — {preview(text, 40)}")
        return True

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "item":
                    self._add_item(msg[1], msg[2])
                elif kind == "toast":
                    self._toast(msg[1])
                elif kind == "progress":
                    self.progress_var.set(msg[1])
                elif kind == "done":
                    self._on_generated(msg[1], msg[2])
                elif kind == "error":
                    self._on_generate_error(msg[1])
                elif kind == "call":
                    msg[1]()
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _toast(self, text):
        if not self.cfg.get("show_toast", True):
            return
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        try:
            t.attributes("-alpha", 0.92)
        except tk.TclError:
            pass
        tk.Label(t, text=text, bg="#222", fg="white", padx=14, pady=8, font=("", 10)).pack()
        t.update_idletasks()
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        w, h = t.winfo_width(), t.winfo_height()
        t.geometry(f"+{sw - w - 24}+{sh - h - 80}")
        t.after(1600, t.destroy)

    # ============================================================ editing
    def _delete_selected(self):
        sel = self._selected()
        if not sel:
            return
        for i in reversed(sel):
            del self.items[i]
        C.save_items(self.items)
        self._refresh_list(select=min(sel[0], len(self.items) - 1))

    def _move(self, d):
        sel = self._selected()
        if len(sel) != 1:
            return
        i, j = sel[0], sel[0] + d
        if 0 <= j < len(self.items):
            self.items[i], self.items[j] = self.items[j], self.items[i]
            C.save_items(self.items)
            self._refresh_list(select=j)

    def _clear_all(self):
        if self.items and messagebox.askyesno("모두 지우기", f"수집된 {len(self.items)}개 항목을 모두 지울까요?"):
            self.items.clear()
            C.save_items(self.items)
            self._refresh_list()

    def _add_from_clipboard(self):
        text = safe_paste()
        if not text.strip():
            messagebox.showinfo("클립보드", "클립보드에 텍스트가 없습니다.")
            return
        self._add_item(text, "manual")

    def _save_detail(self):
        sel = self._selected()
        text = self.detail.get("1.0", "end-1c")
        if len(sel) == 1 and text.strip():
            self.items[sel[0]]["text"] = text
            C.save_items(self.items)
            self._refresh_list(select=sel[0])

    def _add_detail_as_new(self):
        text = self.detail.get("1.0", "end-1c")
        if text.strip():
            self._add_item(text, "manual")

    # ========================================================= generating
    def _generate(self):
        if self.generating:
            return
        if not self.items:
            messagebox.showinfo("정리 문서", "먼저 텍스트를 수집하세요.")
            return
        self.generating = True
        self.gen_btn.config(state="disabled")
        self.progress_var.set("AI 요청 준비 중…")
        cfg = dict(self.cfg)
        items = [dict(it) for it in self.items]
        request = self.request_var.get()

        def work():
            start = time.time()
            try:
                doc = llm.build_document(cfg, items, request, progress=lambda m: self.q.put(("progress", m)))
                self.q.put(("done", doc, time.time() - start))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _save_document(self, doc):
        out = Path(self.cfg["output_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        m = re.search(r"^#\s+(.+)$", doc, re.M)
        title = m.group(1).strip() if m else "정리문서"
        title = re.sub(r'[\\/:*?"<>|\r\n]+', "", title)[:50].strip() or "정리문서"
        path = out / f"{datetime.now():%Y%m%d_%H%M%S}_{title}.md"
        sources = "\n\n".join(f"{i}. {it['text'].strip()}" for i, it in enumerate(self.items, 1))
        path.write_text(
            doc + "\n\n---\n\n<details>\n<summary>원본 수집 자료 ({}개)</summary>\n\n{}\n\n</details>\n".format(
                len(self.items), sources),
            encoding="utf-8",
        )
        return path

    def _on_generated(self, doc, elapsed):
        self.generating = False
        self.gen_btn.config(state="normal")
        try:
            path = self._save_document(doc)
        except OSError as e:
            path = None
            messagebox.showerror("저장 실패", f"문서를 저장하지 못했습니다: {e}")
        self.progress_var.set(f"완료 ({elapsed:.0f}초)" + (f" — 저장됨: {path}" if path else ""))
        ResultWindow(self, doc, path)

    def _on_generate_error(self, err):
        self.generating = False
        self.gen_btn.config(state="normal")
        self.progress_var.set("실패")
        messagebox.showerror("AI 정리 실패", f"{err}\n\n설정에서 LLM 제공자, 주소, 모델, API 키를 확인하세요.")

    # =========================================================== settings
    def _open_settings(self):
        SettingsWindow(self)

    def apply_settings(self, new_cfg):
        self.cfg = new_cfg
        C.save_config(self.cfg)
        self._start_collector()

    def copy_to_clipboard(self, text):
        if self.watcher:
            self.watcher.ignore(text)
        safe_copy(text)

    def _on_close(self):
        self._stop_collector()
        self.root.destroy()


class ResultWindow(tk.Toplevel):
    def __init__(self, app: App, doc: str, path):
        super().__init__(app.root)
        self.app = app
        self.title("정리 문서" + (f" — {path.name}" if path else ""))
        self.geometry("820x640")
        txt = tk.Text(self, wrap="word", padx=10, pady=10)
        sb = ttk.Scrollbar(self, command=txt.yview)
        txt.config(yscrollcommand=sb.set)
        bar = ttk.Frame(self, padding=8)
        bar.pack(side="bottom", fill="x")
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", doc)
        if path:
            ttk.Button(bar, text="파일 열기", command=lambda: open_path(path)).pack(side="left")
            ttk.Button(bar, text="폴더 열기", command=lambda: open_path(path.parent)).pack(side="left", padx=4)
        ttk.Button(bar, text="내용 복사", command=lambda: app.copy_to_clipboard(txt.get("1.0", "end-1c"))).pack(side="left")
        ttk.Button(bar, text="수집 항목 비우기", command=self._clear).pack(side="right")

    def _clear(self):
        self.app._clear_all()


class SettingsWindow(tk.Toplevel):
    def __init__(self, app: App):
        super().__init__(app.root)
        self.app = app
        self.title("설정")
        self.resizable(False, False)
        self.transient(app.root)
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
            "output_language": tk.StringVar(value=cfg["output_language"]),
            "output_dir": tk.StringVar(value=cfg["output_dir"]),
        }
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        r = 0

        def section(title):
            nonlocal r
            ttk.Label(f, text=title, font=("", 11, "bold")).grid(row=r, column=0, columnspan=3, sticky="w", pady=(10, 4))
            r += 1

        def row(label, widget, hint=None):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            widget.grid(row=r, column=1, sticky="we", pady=2)
            if hint:
                ttk.Label(f, text=hint, foreground="#777").grid(row=r, column=2, sticky="w", padx=6)
            r += 1

        section("수집 방식")
        ttk.Radiobutton(f, text="드래그 후 단축키 누르기 (선택 영역을 자동 복사해서 수집)",
                        variable=self.v["capture_mode"], value="hotkey").grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
        ttk.Radiobutton(f, text="복사(Ctrl/Cmd+C)할 때마다 클립보드에서 자동 수집",
                        variable=self.v["capture_mode"], value="clipboard").grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
        row("수집 단축키", ttk.Entry(f, textvariable=self.v["hotkey"], width=40),
            "예: <ctrl>+<alt>+c, <cmd>+<shift>+e, <f9>")
        ttk.Checkbutton(f, text="단축키 수집 후 원래 클립보드 내용 복원", variable=self.v["restore_clipboard"]).grid(
            row=r, column=1, sticky="w"); r += 1
        ttk.Checkbutton(f, text="중복된 내용은 수집하지 않기", variable=self.v["ignore_duplicates"]).grid(
            row=r, column=1, sticky="w"); r += 1
        ttk.Checkbutton(f, text="수집 시 알림 표시", variable=self.v["show_toast"]).grid(
            row=r, column=1, sticky="w"); r += 1

        section("AI (LLM)")
        self.label_to_key = {p["label"]: k for k, p in llm.PROVIDERS.items()}
        self.provider_label = tk.StringVar(value=llm.PROVIDERS.get(cfg["provider"], {}).get("label", ""))
        cb = ttk.Combobox(f, textvariable=self.provider_label, values=list(self.label_to_key), state="readonly", width=44)
        cb.bind("<<ComboboxSelected>>", self._provider_changed)
        row("제공자", cb)
        row("API 주소 (Base URL)", ttk.Entry(f, textvariable=self.v["base_url"], width=46))
        row("API 키", ttk.Entry(f, textvariable=self.v["api_key"], show="•", width=46), "로컬 LLM은 비워두세요")
        row("모델 이름", ttk.Entry(f, textvariable=self.v["model"], width=46))
        row("Temperature", ttk.Entry(f, textvariable=self.v["temperature"], width=10))
        row("한 번에 보낼 최대 글자 수", ttk.Entry(f, textvariable=self.v["max_chars_per_request"], width=10),
            "넘으면 나눠서 정리 후 합침")
        self.test_btn = ttk.Button(f, text="연결 테스트", command=self._test)
        self.test_btn.grid(row=r, column=1, sticky="w", pady=4)
        r += 1

        section("문서")
        row("출력 언어", ttk.Entry(f, textvariable=self.v["output_language"], width=20))
        dir_f = ttk.Frame(f)
        ttk.Entry(dir_f, textvariable=self.v["output_dir"], width=38).pack(side="left", fill="x", expand=True)
        ttk.Button(dir_f, text="찾기", command=self._browse).pack(side="left", padx=4)
        row("저장 폴더", dir_f)
        ttk.Label(f, text="추가 지시사항 (예: 시험 대비용으로, 예시를 많이)").grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 2))
        r += 1
        self.extra = tk.Text(f, height=4, width=60, wrap="word")
        self.extra.insert("1.0", cfg.get("extra_instructions", ""))
        self.extra.grid(row=r, column=0, columnspan=3, sticky="we")
        r += 1

        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(bar, text="취소", command=self.destroy).pack(side="right")
        ttk.Button(bar, text="저장", command=self._save).pack(side="right", padx=6)
        f.columnconfigure(1, weight=1)
        self.grab_set()

    def _provider_changed(self, _e=None):
        old = self.v["provider"].get()
        new = self.label_to_key[self.provider_label.get()]
        od, nd = llm.PROVIDERS.get(old, {}), llm.PROVIDERS[new]
        # 이전 제공자의 기본값을 그대로 쓰고 있었다면 새 기본값으로 교체
        if self.v["base_url"].get() in ("", od.get("base_url")):
            self.v["base_url"].set(nd["base_url"])
        if self.v["model"].get() in ("", od.get("model")):
            self.v["model"].set(nd["model"])
        self.v["provider"].set(new)

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.v["output_dir"].get() or str(Path.home()))
        if d:
            self.v["output_dir"].set(d)

    def _collect(self):
        cfg = dict(self.app.cfg)
        for k, var in self.v.items():
            cfg[k] = var.get()
        cfg["extra_instructions"] = self.extra.get("1.0", "end-1c")
        try:
            cfg["temperature"] = float(cfg["temperature"])
            cfg["max_chars_per_request"] = max(2000, int(cfg["max_chars_per_request"]))
        except ValueError:
            raise ValueError("Temperature와 최대 글자 수는 숫자여야 합니다.")
        if cfg["capture_mode"] == "hotkey":
            try:
                validate_hotkey(cfg["hotkey"])
            except ValueError as e:
                raise ValueError(f"단축키 형식이 올바르지 않습니다: {e}")
        return cfg

    def _test(self):
        try:
            cfg = self._collect()
        except ValueError as e:
            messagebox.showerror("설정 오류", str(e), parent=self)
            return
        self.test_btn.config(state="disabled", text="테스트 중…")

        def work():
            try:
                res = llm.test_connection(cfg)
                msg = ("ok", f"연결 성공!\n모델 응답: {res[:200]}")
            except Exception as e:  # noqa: BLE001
                msg = ("err", str(e))
            self.app.q.put(("call", lambda: self._test_done(msg)))

        threading.Thread(target=work, daemon=True).start()

    def _test_done(self, msg):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.test_btn.config(state="normal", text="연결 테스트")
        if msg[0] == "ok":
            messagebox.showinfo("연결 테스트", msg[1], parent=self)
        else:
            messagebox.showerror("연결 테스트 실패", msg[1], parent=self)

    def _save(self):
        try:
            cfg = self._collect()
        except ValueError as e:
            messagebox.showerror("설정 오류", str(e), parent=self)
            return
        self.app.apply_settings(cfg)
        self.destroy()


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista" if C.SYSTEM == "Windows" else ("aqua" if C.IS_MAC else "clam"))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
