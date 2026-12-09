"""정리 문서 결과 창."""
import re
import tkinter as tk
from tkinter import ttk

import ui_markdown


class ResultWindow(tk.Toplevel):
    def __init__(self, app, doc: str, path):
        super().__init__(app.root)
        self.app, self.doc, self.path = app, doc, path
        self.raw = False
        m = re.search(r"^#\s+(.+)$", doc, re.M)
        title = m.group(1).strip() if m else "정리 문서"
        self.title(title)
        self.geometry("880x760")
        self.minsize(560, 400)
        app.theme.titlebar(self)

        top = ttk.Frame(self, padding=(18, 14, 18, 8))
        top.pack(fill="x")
        ttk.Label(top, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text=str(path) if path else "저장되지 않음", style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

        bar = ttk.Frame(self, padding=(18, 0, 18, 10))
        bar.pack(fill="x")
        if path:
            ttk.Button(bar, text="파일 열기", command=lambda: app.open_path(path)).pack(side="left")
            ttk.Button(bar, text="폴더 열기", command=lambda: app.open_path(path.parent)).pack(side="left", padx=6)
        self.copy_btn = ttk.Button(bar, text="복사", command=self._copy)
        self.copy_btn.pack(side="left")
        self.view_btn = ttk.Button(bar, text="원문 보기", command=self._toggle)
        self.view_btn.pack(side="left", padx=6)
        ttk.Button(bar, text="수집함 비우기", command=app.clear_all).pack(side="right")

        body = ttk.Frame(self, padding=(18, 0, 18, 18))
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, wrap="word", cursor="arrow")
        sb = ttk.Scrollbar(body, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        app.theme.style_text(self.text)
        self.text.configure(padx=28, pady=20, spacing2=3)
        self._render()
        self.bind("<Escape>", lambda e: self.destroy())

    def _render(self):
        if self.raw:
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.insert("1.0", self.doc)
            self.text.configure(state="disabled", font=self.app.theme.font_mono)
        else:
            self.text.configure(font=(self.app.theme.font[0], 11))
            ui_markdown.render(self.text, self.doc, self.app.theme)

    def _toggle(self):
        self.raw = not self.raw
        self.view_btn.configure(text="미리보기" if self.raw else "원문 보기")
        self._render()

    def _copy(self):
        self.app.copy_to_clipboard(self.doc)
        self.copy_btn.configure(text="✓ 복사됨")
        self.after(1500, lambda: self.copy_btn.winfo_exists() and self.copy_btn.configure(text="복사"))
