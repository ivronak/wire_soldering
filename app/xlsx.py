# Chhota .xlsx writer (sirf Python ki apni zipfile se, koi nayi library nahi). xlsx asal me XML files ka zip hota hai.
# Sirf likhta hai: kai sheet, pehli line bold heading, baaki text / number. Formula nahi (text kabhi formula nahi banta).
import io
import re
import zipfile
from xml.sax.saxutils import escape

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
_BAD = re.compile("[^\t\n\r\x20-퟿-�]")          # XML me na chalne wale akshar

# style: 0 = saada, 1 = bold heading, 2 = paisa (#,##0.00)
_STYLES = ('<styleSheet xmlns="%s"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
           '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
           '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
           '<cellXfs count="3"><xf xfId="0"/><xf xfId="0" fontId="1" applyFont="1"/><xf xfId="0" numFmtId="4" applyNumberFormat="1"/></cellXfs></styleSheet>') % _NS


def _column(index):
    # 0 -> A, 25 -> Z, 26 -> AA
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _cell(ref, value, heading):
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return '<c r="%s"%s><v>%r</v></c>' % (ref, ' s="2"' if isinstance(value, float) else "", value)
    text = escape(_BAD.sub("", str(value)))
    return '<c r="%s" t="inlineStr"%s><is><t xml:space="preserve">%s</t></is></c>' % (ref, ' s="1"' if heading else "", text)


def _sheet(header, rows):
    lines = []
    for number, row in enumerate([header] + rows, start=1):
        cells = "".join(_cell("%s%d" % (_column(i), number), value, number == 1) for i, value in enumerate(row))
        lines.append('<row r="%d">%s</row>' % (number, cells))
    # Kuch line khaali ya chhoti bhi hoti hain (Summary sheet ke neeche), isliye r[:i] wali jaanch
    widths = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, min(max([len(str(title))] + [len(str(r[i - 1] or "")) for r in rows if len(r) >= i]) + 3, 45))
                     for i, title in enumerate(header, start=1))
    return '<worksheet xmlns="%s"><cols>%s</cols><sheetData>%s</sheetData></worksheet>' % (_NS, widths, "".join(lines))


def workbook(sheets):
    """sheets = [(sheet ka naam, [heading], [[line], ...])]. Return: .xlsx file ke bytes."""
    return _package([name for name, _h, _r in sheets], [_sheet(header, rows) for _name, header, rows in sheets], _STYLES)


def report_workbook(name, rows, widths, merges=()):
    """Ek sheet jisme har cell ka apna style ho (6.2: report export). rows = [[(value, number format, bold, align) ya None]].
    widths = column ki chaudai, merges = ["A5:C5"]. Text yahan bhi kabhi formula nahi banta."""
    styles, formats, lines = [(None, False, None)], [], []
    for number, row in enumerate(rows, start=1):
        cells = []
        for index, cell in enumerate(row):
            if cell is None:
                continue
            value, fmt, bold, align = cell
            key = (fmt, bold, align)
            if key not in styles:
                styles.append(key)
            if fmt and fmt not in formats:
                formats.append(fmt)
            ref, style = "%s%d" % (_column(index), number), styles.index(key)
            if isinstance(value, (int, float)):
                cells.append('<c r="%s" s="%d"><v>%r</v></c>' % (ref, style, value))
            elif value:
                cells.append('<c r="%s" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, escape(_BAD.sub("", value))))
            else:
                cells.append('<c r="%s" s="%d"/>' % (ref, style))
        lines.append('<row r="%d">%s</row>' % (number, "".join(cells)))

    num_fmts = "".join('<numFmt numFmtId="%d" formatCode="%s"/>' % (164 + i, escape(f, {'"': "&quot;"})) for i, f in enumerate(formats))
    xfs = "".join('<xf xfId="0" numFmtId="%d" fontId="%d" applyNumberFormat="1" applyFont="1"%s>%s</xf>' % (
        164 + formats.index(f) if f else 0, 1 if b else 0, ' applyAlignment="1"' if a else "", '<alignment horizontal="%s" vertical="center"/>' % a if a else "")
        for f, b, a in styles)
    style_xml = ('<styleSheet xmlns="%s">%s<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                 '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                 '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="%d">%s</cellXfs></styleSheet>') % (
                     _NS, '<numFmts count="%d">%s</numFmts>' % (len(formats), num_fmts) if formats else "", len(styles), xfs)
    cols = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i, i, w) for i, w in enumerate(widths, start=1))
    merged = '<mergeCells count="%d">%s</mergeCells>' % (len(merges), "".join('<mergeCell ref="%s"/>' % m for m in merges)) if merges else ""
    sheet = '<worksheet xmlns="%s">%s<sheetData>%s</sheetData>%s</worksheet>' % (_NS, "<cols>%s</cols>" % cols if cols else "", "".join(lines), merged)
    return _package([name], [sheet], style_xml)


def _package(names, sheet_xml, style_xml):
    # xlsx ka dhancha (zip ke andar ki XML files), dono writer isi se
    kind ="application/vnd.openxmlformats-officedocument.spreadsheetml."
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="%ssheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="%sstyles+xml"/>' % (kind, kind)
             + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="%sworksheet+xml"/>' % (i, kind) for i in range(1, len(names) + 1)) + "</Types>")
    root = '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/></Relationships>' % (_PKG, _REL)
    book = '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (_NS, _REL, "".join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name[:31], {'"': "&quot;"}), i, i) for i, name in enumerate(names, start=1)))
    links = '<Relationships xmlns="%s">%s<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/></Relationships>' % (_PKG, "".join(
        '<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, _REL, i) for i in range(1, len(names) + 1)), len(names) + 1, _REL)

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zip_file:
        zip_file.writestr("[Content_Types].xml", types)
        zip_file.writestr("_rels/.rels", root)
        zip_file.writestr("xl/workbook.xml", book)
        zip_file.writestr("xl/_rels/workbook.xml.rels", links)
        zip_file.writestr("xl/styles.xml", style_xml)
        for index, xml in enumerate(sheet_xml, start=1):
            zip_file.writestr("xl/worksheets/sheet%d.xml" % index, xml)
    return out.getvalue()
