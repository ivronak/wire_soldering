# 6.2: Tally view ki kisi bhi report ko Excel me (Alt+E). Report ka wahi page banta hai (wahi permission, wahi figures),
# phir uske andar ki table padh kar .xlsx bana dete hain. Isliye har report ke liye alag export code nahi likhna padta.
# Kya jata hai, kya nahi: print jaisa hi (class "no-print" wali cheez chhoot jati hai); upar se bar graph aur
# class "no-export" wali cheez bhi nahi jati, kyunki Excel me unka matlab nahi.
import re
from datetime import date, datetime
from html.parser import HTMLParser

from flask import Response, request

from app.tally.routes import tally_bp
from app.xlsx import report_workbook

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK = {"div", "p", "ul", "ol", "li", "h1", "h2", "h3", "h4"}
SKIP_TAGS = {"script", "style", "button", "select", "textarea"}
SKIP_CLASSES = {"no-print", "no-export", "rep-tabs", "month-graph", "lookup", "dlg-bg", "toast"}
NUMBER = re.compile(r"^(-?)(\d[\d,]*)(?:\.(\d+))?(?: ?(Dr|Cr|%|[A-Za-z][A-Za-z./]{0,11}))?$")
DAY = re.compile(r"^\d{1,2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-\d{2}$")


class _Reader(HTMLParser):
    """Report page ke .t-content me se line aur table, usi kram me: ("line", kind, text) / ("table", rows)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.blocks, self.buf, self.kind = [], [], [], "note"
        self.table = self.row = self.cell = None

    def _inside(self, name):
        return any(name in classes for _tag, classes in self.stack)

    def _active(self):
        if not self._inside("t-content"):
            return False
        return not any(tag in SKIP_TAGS or classes & SKIP_CLASSES for tag, classes in self.stack)

    def _flush(self):
        text = " ".join("".join(self.buf).split())
        if text:
            self.blocks.append(("line", self.kind, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br":
                self.handle_data(" ")
            return
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        self.stack.append((tag, classes))
        if not self._active():
            return
        if tag == "table":
            self._flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = {"classes": classes, "cells": []}
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"tag": tag, "classes": classes, "parts": [], "bold": 0, "plain": 0,
                         "colspan": int(attrs.get("colspan") or 1), "rowspan": int(attrs.get("rowspan") or 1)}
        elif tag in BLOCK:
            if self.cell is None:
                self._flush()
            else:
                self.cell["parts"].append(" ")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self._active():
            if tag in ("td", "th") and self.cell is not None:
                self.row["cells"].append(self.cell)
                self.cell = None
            elif tag == "tr" and self.row is not None:
                self.table.append(self.row)
                self.row = None
            elif tag == "table" and self.table is not None:
                self.blocks.append(("table", self.table))
                self.table = None
            elif self.cell is None and (tag in BLOCK or (tag == "b" and self._inside("period"))):
                self._flush()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not self._active():
            return
        if self.cell is not None:
            self.cell["parts"].append(data)
            self.cell["bold" if any(t in ("b", "strong") for t, _c in self.stack) else "plain"] += len(data.strip())
        elif self.table is None:
            if not "".join(self.buf).strip():
                self.kind = "title" if self._inside("rep-title") else "company" if self._inside("period") and self.stack[-1][0] == "b" else "note"
            self.buf.append(data)


def _value(text, numeric):
    """Cell ka text -> (value, Excel number format). Raqam sirf number wale column (class "n") me; baaki jagah text hi rehta hai
    (voucher number, HSN jaisi cheezein number ban kar kharab na hon)."""
    if DAY.match(text):
        day = datetime.strptime(text, "%d-%b-%y").date()
        return (day - date(1899, 12, 30)).days, "d-mmm-yy"
    found = NUMBER.match(text) if numeric else None
    if not found:
        return text, None
    sign, whole, frac, unit = found.groups()
    number = float(sign + whole.replace(",", "") + ("." + frac if frac else ""))
    decimals = "." + "0" * len(frac) if frac else ""
    if unit == "%":
        return round(number / 100, 8), "0" + decimals + "%"
    return (number if frac else int(number)), "#,##0" + decimals + (' "%s"' % unit if unit else "")


def _ref(row, column):
    letters, index = "", column + 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return "%s%d" % (letters, row + 1)


def build(html):
    """Report page ka HTML -> (file ka naam, .xlsx bytes). Report na ho to None."""
    reader = _Reader()
    reader.feed(html)
    reader._flush()
    title = next((b[2] for b in reader.blocks if b[0] == "line" and b[1] == "title"), None)
    if title is None:
        return None
    rows, merges, widths, previous = [], [], {}, None
    for block in reader.blocks:
        if previous is not None and "table" in (block[0], previous):
            rows.append([])                                   # table ke upar neeche ek khaali line
        previous = block[0]
        if block[0] == "line":
            _type, kind, text = block
            rows.append([(text, None, kind in ("title", "company"), None)])
            continue
        start, taken = len(rows), {}
        for r, line in enumerate(block[1]):
            column = 0
            for cell in line["cells"]:
                while (r, column) in taken:                   # upar wale rowspan ne jagah le rakhi hai
                    column += 1
                text = " ".join("".join(cell["parts"]).split())
                numeric = "n" in cell["classes"]
                value, fmt = _value(text, numeric and cell["tag"] == "td")
                bold = (cell["tag"] == "th" or bool(line["classes"] & {"tot", "grp"}) or bool(cell["classes"] & {"grpc", "amt"})
                        or (cell["bold"] > 0 and cell["plain"] == 0))
                align = "center" if cell["colspan"] > 1 and numeric else "right" if numeric else None
                for dr in range(cell["rowspan"]):
                    for dc in range(cell["colspan"]):
                        taken[(r + dr, column + dc)] = (value, fmt, bold, align) if dr == 0 and dc == 0 else ("", None, bold, align)
                if cell["colspan"] > 1 or cell["rowspan"] > 1:
                    merges.append("%s:%s" % (_ref(start + r, column), _ref(start + r + cell["rowspan"] - 1, column + cell["colspan"] - 1)))
                if cell["colspan"] == 1:
                    widths[column] = max(widths.get(column, 8), min(len(text) + 3, 45))
                column += cell["colspan"]
        height = max([r + 1 for r, _c in taken] or [0])
        for r in range(height):
            last = max([c for row, c in taken if row == r] or [-1])
            rows.append([taken.get((r, c)) for c in range(last + 1)])
    period = next((b[2] for b in reader.blocks if b[0] == "line" and b[1] == "note"), "")
    name = re.sub(r"[^A-Za-z0-9]+", "-", "%s %s" % (title.title(), period)).strip("-")[:80] or "Report"
    sheet = " ".join(re.sub(r"[\[\]:*?/\\]", " ", title.title()).split())[:31] or "Report"
    columns = max(widths) + 1 if widths else 0
    return name, report_workbook(sheet, rows, [widths.get(i, 8) for i in range(columns)], merges)


@tally_bp.after_request
def export_report(response):
    # ?export=xlsx: page ban chuka (guard ne permission dekh li), ab usi ko file me badal do
    if request.args.get("export") != "xlsx" or not (request.endpoint or "").startswith("tally.r_"):
        return response
    if response.status_code != 200 or response.mimetype != "text/html":
        return response
    built = build(response.get_data(as_text=True))
    if built is None:
        return response
    name, content = built
    return Response(content, mimetype=MIME, headers={"Content-Disposition": 'attachment; filename="%s.xlsx"' % name})
