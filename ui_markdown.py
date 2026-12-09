"""tk.Text 위에 간단한 Markdown 렌더링 (제목, 목록, 인용, 코드, 표, 굵게/기울임/코드)."""
import re
import tkinter as tk
import tkinter.font as tkfont

INLINE = re.compile(r"(\*\*[^*\n]+\*\*|`[^`\n]+`|(?<![*\w])\*[^*\n]+\*(?!\*))")


def _setup_tags(t: tk.Text, theme):
    c = theme.c
    fam, mono = theme.font[0], theme.font_mono[0]
    t.tag_configure("h1", font=(fam, 19, "bold"), spacing1=6, spacing3=10)
    t.tag_configure("h2", font=(fam, 15, "bold"), spacing1=18, spacing3=6, foreground=c["accent"])
    t.tag_configure("h3", font=(fam, 12, "bold"), spacing1=12, spacing3=4)
    t.tag_configure("p", spacing3=4)
    t.tag_configure("li", lmargin1=14, lmargin2=32, spacing3=3)
    t.tag_configure("li2", lmargin1=34, lmargin2=52, spacing3=3)
    t.tag_configure("quote", lmargin1=16, lmargin2=16, foreground=c["quote"], spacing1=2, spacing3=4)
    t.tag_configure("code", font=(mono, 10), background=c["code_bg"], lmargin1=14, lmargin2=14)
    t.tag_configure("hr", foreground=c["border"], justify="center")
    t.tag_configure("hr_left", foreground=c["border"], lmargin1=14, font=(fam, 11))
    t.tag_configure("b", font=(fam, 11, "bold"))
    t.tag_configure("i", font=(fam, 11, "italic"))
    t.tag_configure("ic", font=(mono, 10), background=c["code_bg"])


def _inline(t: tk.Text, text: str, base: tuple):
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            t.insert("end", text[pos:m.start()], base)
        tok = m.group(0)
        if tok.startswith("**"):
            t.insert("end", tok[2:-2], base + ("b",))
        elif tok.startswith("`"):
            t.insert("end", tok[1:-1], base + ("ic",))
        else:
            t.insert("end", tok[1:-1], base + ("i",))
        pos = m.end()
    t.insert("end", text[pos:] + "\n", base)


def _table(t: tk.Text, rows, theme, idx):
    """실제 글자 폭(픽셀)으로 탭 위치를 계산해 표를 정렬."""
    cells = [[c.strip().replace("**", "") for c in r.strip().strip("|").split("|")] for r in rows
             if not re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", r)]
    if not cells:
        return
    n = max(len(r) for r in cells)
    cells = [r + [""] * (n - len(r)) for r in cells]
    fam = theme.font[0]
    body = tkfont.Font(root=t, family=fam, size=11)
    bold = tkfont.Font(root=t, family=fam, size=11, weight="bold")
    gap, left = 28, 14
    widths = [max(bold.measure(cells[0][i]), *(body.measure(r[i]) for r in cells[1:])) for i in range(n)]
    stops, x = [], left
    for w in widths[:-1]:
        x += w + gap
        stops.append(x)
    tag, head = f"table{idx}", f"thead{idx}"
    c = theme.c
    t.tag_configure(tag, tabs=stops, lmargin1=left, lmargin2=left, font=body, spacing1=3, spacing3=3)
    t.tag_configure(head, tabs=stops, lmargin1=left, lmargin2=left, font=bold, spacing1=6, spacing3=4,
                    foreground=c["accent"])
    rule = "─" * max(8, (sum(widths) + gap * (n - 1)) // max(body.measure("─"), 1))
    t.insert("end", "\t".join(cells[0]) + "\n", (head,))
    t.insert("end", rule + "\n", ("hr_left",))
    for r in cells[1:]:
        t.insert("end", "\t".join(r) + "\n", (tag,))
    t.insert("end", "\n", ("p",))


def render(t: tk.Text, md: str, theme):
    t.configure(state="normal")
    t.delete("1.0", "end")
    _setup_tags(t, theme)
    lines = md.replace("\r\n", "\n").split("\n")
    i = tables = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            i += 1
            block = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            t.insert("end", "\n".join(block) + "\n", ("code",))
        elif s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            tables += 1
            _table(t, rows, theme, tables)
            continue
        elif m := re.match(r"^(#{1,6})\s+(.*)", s):
            level = min(len(m.group(1)), 3)
            _inline(t, m.group(2), (f"h{level}",))
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            t.insert("end", "─" * 40 + "\n", ("hr",))
        elif s.startswith(">"):
            _inline(t, "▍ " + s.lstrip(">").strip(), ("quote",))
        elif m := re.match(r"^(\s*)([-*+])\s+(.*)", line):
            tag = "li2" if len(m.group(1)) >= 2 else "li"
            _inline(t, "•  " + m.group(3), (tag,))
        elif m := re.match(r"^(\s*)(\d+[.)])\s+(.*)", line):
            tag = "li2" if len(m.group(1)) >= 2 else "li"
            _inline(t, f"{m.group(2)}  " + m.group(3), (tag,))
        elif s.startswith("<details") or s.startswith("</details") or s.startswith("<summary"):
            pass
        elif not s:
            t.insert("end", "\n", ("p",))
        else:
            _inline(t, s, ("p",))
        i += 1
    t.configure(state="disabled")
