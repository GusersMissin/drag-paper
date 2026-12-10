"""DragPaper — 드래그/복사한 텍스트를 모아 AI로 정리 문서를 만드는 데스크톱 앱."""
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
import uuid
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import config as C
import llm
from collector import ClipboardWatcher, HotkeyCollector, pretty_hotkey, safe_copy, safe_paste
from ui_result import ResultWindow
from ui_settings import SettingsWindow
from ui_theme import Theme

MOD = "Command" if C.IS_MAC else "Control"
MOD_LABEL = "⌘" if C.IS_MAC else "Ctrl"


def preview(text, n=80):
    t = " ".join(text.split())
    return t if len(t) <= n else t[: n - 1] + "…"


class PlaceholderEntry(ttk.Entry):
    """비어 있을 때 회색 안내 문구를 보여주는 Entry."""

    def __init__(self, master, placeholder, muted, **kw):
        self.var = tk.StringVar()
        super().__init__(master, textvariable=self.var, **kw)
        self.placeholder = placeholder
        self.muted = muted
        self._showing = False
        self.bind("<FocusIn>", self._hide)
        self.bind("<FocusOut>", self._show)
        self._show()

    def set_muted(self, color):
        self.muted = color
        if self._showing:
            self.configure(foreground=color)

    def _show(self, _e=None):
        if not self.var.get():
            self._showing = True
            self.configure(foreground=self.muted)
            self.var.set(self.placeholder)

    def _hide(self, _e=None):
        if self._showing:
            self._showing = False
            self.var.set("")
            self.configure(foreground="")

    def value(self):
        return "" if self._showing else self.var.get()


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = C.load_config()
        self.items = C.load_items()
        for it in self.items:
            it.setdefault("id", uuid.uuid4().hex)
        self.q = queue.Queue()
        self.collector = None
        self.watcher = None
        self.collecting = True
        self.gen_token = 0
        self.generating = False
        self._save_job = None
        self._drag = None
        self._undo = []  # 수집함 스냅샷 (실행 취소용)
        self._redo = []  # 되돌린 스냅샷 (다시 실행용)
        self._edit_snap_id = None

        self.theme = Theme(root)
        self.theme.apply(self.cfg.get("theme", "system"))
        self.theme.on_change(self._theme_changed)

        root.title("DragPaper")
        root.geometry(self.cfg.get("window_geometry") or "1000x660")
        root.minsize(760, 480)
        self._build()
        self.theme.titlebar(root)
        self._refresh()
        self._start_collector()
        root.after(100, self._poll)
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.bind(f"<{MOD}-Return>", lambda e: self._generate())
        root.bind(f"<{MOD}-comma>", lambda e: self.open_settings())

    # ================================================================== UI
    def _build(self):
        # 헤더
        head = ttk.Frame(self.root, padding=(20, 16, 20, 10))
        head.pack(fill="x")
        ttk.Label(head, text="DragPaper", style="Title.TLabel").pack(side="left")
        self.status_lbl = ttk.Label(head, text="", style="StatusOn.TLabel")
        self.status_lbl.pack(side="left", padx=(18, 8))
        self.hotkey_lbl = ttk.Label(head, text="", style="Chip.TLabel")
        self.hotkey_lbl.pack(side="left")
        ttk.Button(head, text="설정", command=self.open_settings).pack(side="right")
        ttk.Button(head, text="문서 폴더", command=self._open_output_dir).pack(side="right", padx=8)
        self.toggle_btn = ttk.Button(head, text="일시정지", width=8, command=self._toggle_collect)
        self.toggle_btn.pack(side="right")

        # 하단 (본문보다 먼저 배치해야 창이 작아져도 잘리지 않음)
        st = ttk.Frame(self.root, padding=(20, 0, 20, 12))
        st.pack(side="bottom", fill="x")
        self.progress = ttk.Progressbar(st, mode="indeterminate", length=120)
        self.progress_lbl = ttk.Label(st, text="", style="Muted.TLabel")
        self.progress_lbl.pack(side="left")
        self.manage_lbl = ttk.Label(st, text="모델 관리 ›", style="Muted.TLabel", cursor="hand2")
        self.manage_lbl.pack(side="right")
        self.manage_lbl.bind("<Button-1>", lambda e: self.open_settings(tab="ai"))

        foot = ttk.Frame(self.root, padding=(20, 14, 20, 8))
        foot.pack(side="bottom", fill="x")
        self.request = PlaceholderEntry(foot, "문서 주제나 요청 (선택) · 예: 시험 대비용으로 정리",
                                        muted=self.theme.c["muted"])
        self.request.pack(side="left", fill="x", expand=True, ipady=3)
        self.request.bind("<Return>", lambda e: self._generate())
        # 사용할 모델 빠른 교체
        self.model_var = tk.StringVar()
        self.model_cb = ttk.Combobox(foot, textvariable=self.model_var, state="readonly", width=26)
        self.model_cb.pack(side="left", padx=(10, 0), ipady=3)
        self.model_cb.bind("<<ComboboxSelected>>", self._model_switched)
        self.gen_btn = ttk.Button(foot, text="정리 문서 만들기", style="Accent.TButton", width=16,
                                  command=self._generate)
        self.gen_btn.pack(side="left", padx=(10, 0), ipady=3)

        # 본문
        pane = ttk.PanedWindow(self.root, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=20)

        left = ttk.Frame(pane, style="Card.TFrame", padding=12)
        lh = ttk.Frame(left)
        lh.pack(fill="x", pady=(0, 8))
        ttk.Label(lh, text="수집함", style="Section.TLabel").pack(side="left")
        self.count_lbl = ttk.Label(lh, text="", style="Muted.TLabel")
        self.count_lbl.pack(side="left", padx=8)
        # 삭제·병합 등 자주 쓰는 버튼과 떨어뜨려 실수로 누르지 않게 함 (먼저 배치해 좁아져도 안 잘림)
        ttk.Button(lh, text="모두 비우기", command=self.clear_all).pack(side="right")
        self.redo_btn = ttk.Button(lh, text="↷", width=3, command=self.redo, state="disabled")
        self.redo_btn.pack(side="right", padx=(4, 14))
        self.undo_btn = ttk.Button(lh, text="↶", width=3, command=self.undo, state="disabled")
        self.undo_btn.pack(side="right")
        self._tooltip(self.undo_btn, f"실행 취소 ({MOD_LABEL}+Z)")
        self._tooltip(self.redo_btn, f"다시 실행 ({MOD_LABEL}+Y)")

        tf = ttk.Frame(left)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("no", "text", "len"), show="headings", selectmode="extended")
        self.tree.heading("no", text="#")
        self.tree.heading("text", text="내용", anchor="w")
        self.tree.heading("len", text="글자", anchor="e")
        self.tree.column("no", width=40, minwidth=40, stretch=False, anchor="center")
        self.tree.column("text", width=260, minwidth=100, stretch=True, anchor="w")
        self.tree.column("len", width=64, minwidth=50, stretch=False, anchor="e")
        sb = ttk.Scrollbar(tf, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_select())
        self.tree.bind("<Delete>", lambda e: self._delete_selected())
        self.tree.bind("<BackSpace>", lambda e: self._delete_selected())
        self.tree.bind(f"<{MOD}-z>", lambda e: self.undo())
        self.tree.bind(f"<{MOD}-y>", lambda e: self.redo())
        self.tree.bind(f"<{MOD}-Shift-Z>", lambda e: self.redo())
        self.tree.bind("<ButtonPress-1>", self._drag_start)
        self.tree.bind("<B1-Motion>", self._drag_motion)
        self.tree.bind("<ButtonRelease-1>", self._drag_end)
        self.tree.bind("<Button-3>" if not C.IS_MAC else "<Button-2>", self._context_menu)
        if C.IS_MAC:
            self.tree.bind("<Control-Button-1>", self._context_menu)
        self.empty_lbl = ttk.Label(tf, text="", style="Muted.TLabel", justify="center", anchor="center")

        lb = ttk.Frame(left)
        lb.pack(fill="x", pady=(10, 0))
        ttk.Button(lb, text="붙여넣기", command=self._add_from_clipboard).pack(side="left")
        ttk.Button(lb, text="메모 추가", command=self._add_memo).pack(side="left", padx=6)
        ttk.Button(lb, text="삭제", command=self._delete_selected).pack(side="right")
        self.merge_btn = ttk.Button(lb, text="병합", command=self._merge_selected, state="disabled")
        self.merge_btn.pack(side="right", padx=6)
        pane.add(left, weight=1)

        right = ttk.Frame(pane, style="Card.TFrame", padding=12)
        rh = ttk.Frame(right)
        rh.pack(fill="x", pady=(0, 8))
        ttk.Label(rh, text="내용", style="Section.TLabel").pack(side="left")
        self.meta_lbl = ttk.Label(rh, text="", style="Muted.TLabel")
        self.meta_lbl.pack(side="left", padx=8)
        self.saved_lbl = ttk.Label(rh, text="", style="Muted.TLabel")
        self.saved_lbl.pack(side="right")
        self.detail = tk.Text(right, wrap="word", undo=True, width=30, height=10)
        self.theme.style_text(self.detail)
        self.detail.pack(fill="both", expand=True)
        self.detail.bind("<<Modified>>", self._on_detail_modified)
        pane.add(right, weight=1)

    def _tooltip(self, widget, text):
        tip = []

        def hide(_e=None):
            while tip:
                tip.pop().destroy()

        def show(_e=None):
            hide()
            c = self.theme.c
            t = tk.Toplevel(widget)
            t.overrideredirect(True)
            t.attributes("-topmost", True)
            tk.Label(t, text=text, bg=c["toast_bg"], fg=c["toast_fg"], padx=8, pady=4,
                     font=self.theme.font).pack()
            t.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
            tip.append(t)

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", hide, add="+")
        widget.bind("<ButtonPress>", hide, add="+")

    def _theme_changed(self):
        self.request.set_muted(self.theme.c["muted"])

    def _update_header(self):
        hk = self.cfg["capture_mode"] == "hotkey"
        if not self.collecting:
            self.status_lbl.configure(text="● 일시정지", style="StatusOff.TLabel")
        else:
            self.status_lbl.configure(text="● 수집 중", style="StatusOn.TLabel")
        self.hotkey_lbl.configure(text=pretty_hotkey(self.cfg["hotkey"]) if hk else "복사 감지")
        self.toggle_btn.configure(text="일시정지" if self.collecting else "다시 시작")
        profiles = self.cfg["profiles"]
        self.model_cb.configure(values=[llm.profile_label(p) for p in profiles])
        active = C.active_profile(self.cfg)
        self.model_cb.current(profiles.index(active))

    def _model_switched(self, _e=None):
        idx = self.model_cb.current()
        if idx < 0:
            return
        p = self.cfg["profiles"][idx]
        if p["id"] != self.cfg["active_profile"]:
            self.cfg["active_profile"] = p["id"]
            C.save_config(self.cfg)
            self._toast(f"AI 모델 · {llm.profile_label(p)}")
        self.model_cb.selection_clear()

    def _empty_text(self):
        if self.cfg["capture_mode"] == "hotkey":
            how = f"텍스트를 드래그하고  {pretty_hotkey(self.cfg['hotkey'])}"
        else:
            how = f"텍스트를 복사하면 ({MOD_LABEL} + C) 자동으로 모입니다"
        return f"아직 수집한 내용이 없어요\n\n{how}"

    def _refresh(self, select_id=None):
        self.tree.delete(*self.tree.get_children())
        for i, it in enumerate(self.items, 1):
            self.tree.insert("", "end", iid=it["id"], values=(i, preview(it["text"]) or "(빈 메모)",
                                                              f"{len(it['text']):,}"))
        total = sum(len(it["text"]) for it in self.items)
        self.count_lbl.configure(text=f"{len(self.items)}개 · {total:,}자" if self.items else "")
        if self.items:
            self.empty_lbl.place_forget()
        else:
            self.empty_lbl.configure(text=self._empty_text())
            self.empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
        if select_id and self.tree.exists(select_id):
            self.tree.selection_set(select_id)
            self.tree.see(select_id)
        else:
            self._on_select()
        self._update_header()

    # ============================================================ selection
    def _sel_ids(self):
        return list(self.tree.selection())

    def _item(self, iid):
        return next((it for it in self.items if it["id"] == iid), None)

    def _on_select(self):
        self._flush_detail()
        self._drop_empty_memos(keep=self._sel_ids())
        ids = self._sel_ids()
        self._edit_snap_id = None
        self.merge_btn.configure(state="normal" if len(ids) >= 2 else "disabled")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.saved_lbl.configure(text="")
        if len(ids) == 1 and (it := self._item(ids[0])):
            self.detail.insert("1.0", it["text"])
            src = {"hotkey": "단축키", "clipboard": "복사", "manual": "직접"}.get(it.get("source"), "")
            t = it.get("time", "")[5:16].replace("T", " ")
            self.meta_lbl.configure(text=" · ".join(x for x in (src, t) if x))
        else:
            self.meta_lbl.configure(text=f"{len(ids)}개 선택됨" if ids else "")
            if len(ids) != 1:
                self.detail.configure(state="disabled")
        self.detail.edit_reset()
        self.detail.edit_modified(False)

    def _on_detail_modified(self, _e=None):
        if not self.detail.edit_modified():
            return
        self.detail.edit_modified(False)
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self.saved_lbl.configure(text="수정 중…")
        self._save_job = self.root.after(500, self._flush_detail)

    def _flush_detail(self):
        if not self._save_job:
            return
        self.root.after_cancel(self._save_job)
        self._save_job = None
        ids = self._sel_ids()
        if len(ids) != 1 or not (it := self._item(ids[0])):
            return
        text = self.detail.get("1.0", "end-1c")
        if text != it["text"]:
            if self._edit_snap_id != it["id"]:  # 한 번의 편집은 한 단계로 되돌림
                self._push_undo()
                self._edit_snap_id = it["id"]
            it["text"] = text
            C.save_items(self.items)
            idx = self.items.index(it) + 1
            self.tree.item(it["id"], values=(idx, preview(text) or "(빈 메모)", f"{len(text):,}"))
            total = sum(len(x["text"]) for x in self.items)
            self.count_lbl.configure(text=f"{len(self.items)}개 · {total:,}자")
        self.saved_lbl.configure(text="✓ 저장됨")

    def _drop_empty_memos(self, keep=()):
        before = len(self.items)
        self.items = [it for it in self.items if it["text"].strip() or it["id"] in keep]
        if len(self.items) != before:
            C.save_items(self.items)
            self.root.after_idle(lambda: self._refresh(select_id=keep[0] if keep else None))

    # ================================================================= undo
    def _snapshot(self):
        return [dict(it) for it in self.items]

    def _update_history_btns(self):
        self.undo_btn.configure(state="normal" if self._undo else "disabled")
        self.redo_btn.configure(state="normal" if self._redo else "disabled")

    def _push_undo(self):
        """수집함을 바꾸기 직전에 호출. 새 변경이 생기면 다시 실행 기록은 버린다."""
        self._undo.append(self._snapshot())
        del self._undo[:-50]
        self._redo.clear()
        self._edit_snap_id = None
        self._update_history_btns()

    def undo(self):
        self._step(self._undo, self._redo, "↶  되돌렸어요")

    def redo(self):
        self._step(self._redo, self._undo, "↷  다시 실행했어요")

    def _step(self, src, dst, msg):
        self._flush_detail()
        current = self._snapshot()
        snap = None
        while src:  # 현재와 똑같은 기록(예: 버려진 빈 메모)은 건너뜀
            snap = src.pop()
            if snap != current:
                break
            snap = None
        self._edit_snap_id = None
        if snap is None:
            self._update_history_btns()
            return
        dst.append(current)
        self._update_history_btns()
        keep = [i for i in self._sel_ids() if any(it["id"] == i for it in snap)]
        self._save_job = None
        self.items = snap
        C.save_items(self.items)
        self._refresh()
        if keep:
            self.tree.selection_set(keep)
            self.tree.see(keep[0])
        self._toast(msg)

    # ======================================================= drag reorder
    def _drag_start(self, e):
        row = self.tree.identify_row(e.y)
        self._drag = row if row and self.tree.identify_region(e.x, e.y) == "cell" else None

    def _drag_motion(self, e):
        if not self._drag:
            return
        target = self.tree.identify_row(e.y)
        if target and target != self._drag:
            self.tree.move(self._drag, "", self.tree.index(target))
            self.tree.configure(cursor="fleur")

    def _drag_end(self, _e):
        if not self._drag:
            return
        self.tree.configure(cursor="")
        order = list(self.tree.get_children())
        if order != [it["id"] for it in self.items]:
            self._push_undo()
            pos = {iid: i for i, iid in enumerate(order)}
            self.items.sort(key=lambda it: pos[it["id"]])
            C.save_items(self.items)
            self._refresh(select_id=self._drag)
        self._drag = None

    def _move(self, d):
        ids = self._sel_ids()
        if len(ids) != 1:
            return
        it = self._item(ids[0])
        i = self.items.index(it)
        j = i + d
        if 0 <= j < len(self.items):
            self._push_undo()
            self.items[i], self.items[j] = self.items[j], self.items[i]
            C.save_items(self.items)
            self._refresh(select_id=it["id"])

    def _context_menu(self, e):
        row = self.tree.identify_row(e.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="위로 이동", command=lambda: self._move(-1))
        m.add_command(label="아래로 이동", command=lambda: self._move(1))
        m.add_separator()
        if len(self._sel_ids()) >= 2:
            m.add_command(label=f"{len(self._sel_ids())}개 병합", command=self._merge_selected)
        m.add_command(label="내용 복사", command=self._copy_selected)
        m.add_command(label="삭제", command=self._delete_selected)
        m.tk_popup(e.x_root, e.y_root)

    # ============================================================ collecting
    def _start_collector(self):
        self._stop_collector()
        if not self.collecting:
            return
        if self.cfg["capture_mode"] == "hotkey":
            try:
                self.collector = HotkeyCollector(
                    self.cfg["hotkey"],
                    on_text=lambda t, s: self.q.put(("item", t, s)),
                    on_error=lambda m: self.q.put(("toast", m, "warn")),
                    restore_clipboard=self.cfg.get("restore_clipboard", True),
                )
                self.collector.start()
            except Exception as e:  # noqa: BLE001
                self.collector = None
                messagebox.showerror("단축키 오류", f"단축키를 등록할 수 없습니다.\n{e}\n\n설정에서 다시 등록하세요.")
        else:
            self.watcher = ClipboardWatcher(on_text=lambda t, s: self.q.put(("item", t, s)))
            self.watcher.start()

    def _stop_collector(self):
        if self.collector:
            self.collector.stop()
            self.collector = None
        if self.watcher:
            self.watcher.stop()
            self.watcher = None

    def pause_collector(self):
        self._stop_collector()

    def resume_collector(self):
        self._start_collector()

    def _toggle_collect(self):
        self.collecting = not self.collecting
        self._start_collector() if self.collecting else self._stop_collector()
        self._update_header()

    def _add_item(self, text, source="manual"):
        text = text.strip("\r\n")
        if len(text.strip()) < int(self.cfg.get("min_chars", 1)):
            return False
        if self.cfg.get("ignore_duplicates", True) and any(it["text"] == text for it in self.items):
            self._toast("이미 수집된 내용이에요", "warn")
            return False
        it = {"id": uuid.uuid4().hex, "text": text, "source": source,
              "time": datetime.now().isoformat(timespec="seconds")}
        self._push_undo()
        self.items.append(it)
        C.save_items(self.items)
        self._refresh(select_id=it["id"])
        self._toast(f"✓  수집됨 · {len(self.items)}개")
        return True

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "item":
                    self._add_item(msg[1], msg[2])
                elif kind == "toast":
                    self._toast(msg[1], msg[2] if len(msg) > 2 else "info")
                elif kind == "progress":
                    if msg[1] == self.gen_token:
                        self.progress_lbl.configure(text=msg[2])
                elif kind == "done":
                    if msg[1] == self.gen_token:
                        self._on_generated(msg[2], msg[3])
                elif kind == "error":
                    if msg[1] == self.gen_token:
                        self._on_generate_error(msg[2])
                elif kind == "call":
                    msg[1]()
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _toast(self, text, kind="info"):
        if not self.cfg.get("show_toast", True):
            return
        c = self.theme.c
        t = tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        try:
            t.attributes("-alpha", 0.95)
        except tk.TclError:
            pass
        bar = c["warn"] if kind == "warn" else c["accent"]
        frame = tk.Frame(t, bg=c["toast_bg"])
        frame.pack()
        tk.Frame(frame, bg=bar, width=4).pack(side="left", fill="y")
        tk.Label(frame, text=text, bg=c["toast_bg"], fg=c["toast_fg"], padx=16, pady=10,
                 font=self.theme.font).pack(side="left")
        t.update_idletasks()
        sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
        t.geometry(f"+{sw - t.winfo_width() - 24}+{sh - t.winfo_height() - 72}")
        t.after(1800, t.destroy)

    # =============================================================== editing
    def _delete_selected(self):
        ids = set(self._sel_ids())
        if not ids:
            return
        idx = min(i for i, it in enumerate(self.items) if it["id"] in ids)
        self._flush_detail()
        self._push_undo()
        self.items = [it for it in self.items if it["id"] not in ids]
        C.save_items(self.items)
        nxt = self.items[min(idx, len(self.items) - 1)]["id"] if self.items else None
        self._refresh(select_id=nxt)

    def _merge_selected(self):
        """선택한 블록들을 목록 순서대로 이어 붙여 하나로 만든다."""
        ids = set(self._sel_ids())
        picked = [it for it in self.items if it["id"] in ids]
        if len(picked) < 2:
            self._toast(f"병합할 블록을 두 개 이상 선택하세요 ({MOD_LABEL}/Shift + 클릭)", "warn")
            return
        self._flush_detail()
        self._push_undo()
        merged = dict(picked[0], id=uuid.uuid4().hex,
                      text="\n\n".join(it["text"].strip("\r\n") for it in picked if it["text"].strip()))
        idx = self.items.index(picked[0])
        self.items = [it for it in self.items if it["id"] not in ids]
        self.items.insert(idx, merged)
        C.save_items(self.items)
        self._refresh(select_id=merged["id"])
        self._toast(f"✓  {len(picked)}개를 하나로 병합했어요")

    def _copy_selected(self):
        texts = [it["text"] for it in self.items if it["id"] in self._sel_ids()]
        if texts:
            self.copy_to_clipboard("\n\n".join(texts))

    def clear_all(self):
        if self.items and messagebox.askyesno("비우기", f"수집한 {len(self.items)}개를 모두 지울까요?"):
            self._flush_detail()
            self._push_undo()
            self.items = []
            C.save_items(self.items)
            self._refresh()

    def _add_from_clipboard(self):
        text = safe_paste()
        if not text.strip():
            self._toast("클립보드에 텍스트가 없어요", "warn")
            return
        self._add_item(text, "manual")

    def _add_memo(self):
        it = {"id": uuid.uuid4().hex, "text": "", "source": "manual",
              "time": datetime.now().isoformat(timespec="seconds")}
        self._push_undo()
        self.items.append(it)
        self._refresh(select_id=it["id"])
        self.root.after_idle(self.detail.focus_set)

    # ============================================================ generating
    def _generate(self):
        if self.generating:  # 진행 중이면 취소
            self.gen_token += 1
            self._end_generating("취소했어요")
            return
        self._flush_detail()
        items = [dict(it) for it in self.items if it["text"].strip()]
        if not items:
            self._toast("먼저 텍스트를 수집하세요", "warn")
            return
        cfg = C.llm_config(self.cfg)
        label = llm.profile_label(C.active_profile(self.cfg))
        if not (cfg.get("model") or "").strip():
            messagebox.showinfo("모델 설정", f"'{label}'에 모델 이름이 없어요.\n설정 > AI 모델에서 선택하세요.")
            self.open_settings(tab="ai")
            return
        self.generating = True
        self.gen_token += 1
        token = self.gen_token
        self.gen_btn.configure(text="취소", style="TButton")
        self.model_cb.configure(state="disabled")
        self.progress.pack(side="left", padx=(0, 10), before=self.progress_lbl)
        self.progress.start(12)
        self.progress_lbl.configure(text=f"{label}에 보내는 중…")
        request = self.request.value()

        def work():
            start = time.time()
            try:
                doc = llm.build_document(cfg, items, request,
                                         progress=lambda m: self.q.put(("progress", token, m)))
                self.q.put(("done", token, (doc, items), time.time() - start))
            except Exception as e:  # noqa: BLE001
                self.q.put(("error", token, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _end_generating(self, text):
        self.generating = False
        self.model_cb.configure(state="readonly")
        self.progress.stop()
        self.progress.pack_forget()
        self.gen_btn.configure(text="정리 문서 만들기", style="Accent.TButton")
        self.progress_lbl.configure(text=text)

    def _save_document(self, doc, items):
        out = Path(self.cfg["output_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        m = re.search(r"^#\s+(.+)$", doc, re.M)
        title = m.group(1).strip() if m else "정리문서"
        title = re.sub(r'[\\/:*?"<>|\r\n#]+', "", title)[:50].strip() or "정리문서"
        path = out / f"{datetime.now():%Y%m%d_%H%M}_{title}.md"
        sources = "\n\n".join(f"{i}. {it['text'].strip()}" for i, it in enumerate(items, 1))
        path.write_text(f"{doc}\n\n---\n\n<details>\n<summary>원본 수집 자료 ({len(items)}개)</summary>\n\n"
                        f"{sources}\n\n</details>\n", encoding="utf-8")
        return path

    def _on_generated(self, result, elapsed):
        doc, items = result
        try:
            path = self._save_document(doc, items)
            self._end_generating(f"✓ 완료 · {elapsed:.0f}초 · {path.name}")
        except OSError as e:
            path = None
            self._end_generating("저장 실패")
            messagebox.showerror("저장 실패", f"문서를 저장하지 못했어요.\n{e}")
        ResultWindow(self, doc, path)

    def _on_generate_error(self, err):
        self._end_generating("✕ 실패")
        messagebox.showerror("정리 실패", f"{err}\n\n설정 > AI 모델에서 주소·모델·API 키를 확인하세요.")

    # ================================================================ misc
    def open_settings(self, tab=None):
        SettingsWindow(self, tab=tab)

    def apply_settings(self, new_cfg):
        theme_changed = new_cfg.get("theme") != self.cfg.get("theme")
        self.cfg = new_cfg
        C.save_config(self.cfg)
        if theme_changed:
            self.theme.apply(self.cfg["theme"])
            self.theme.titlebar(self.root)
        self._start_collector()
        self._refresh(select_id=(self._sel_ids() or [None])[0])

    def open_path(self, path):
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

    def _open_output_dir(self):
        d = Path(self.cfg["output_dir"]).expanduser()
        d.mkdir(parents=True, exist_ok=True)
        self.open_path(d)

    def copy_to_clipboard(self, text):
        if self.watcher:
            self.watcher.ignore(text)
        safe_copy(text)

    def _on_close(self):
        self._flush_detail()
        self._drop_empty_memos()
        if self.root.state() == "normal":
            self.cfg["window_geometry"] = self.root.geometry()
            C.save_config(self.cfg)
        self._stop_collector()
        self.root.destroy()


def main():
    if C.SYSTEM == "Windows":
        try:  # 고해상도 화면에서 흐릿하지 않게
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    root = tk.Tk()
    root.withdraw()  # 화면 구성이 끝난 뒤 표시 (깜빡임 방지)
    App(root)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
