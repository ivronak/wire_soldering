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
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="%ssheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="%sstyles+xml"/>' % (kind, kind)
             + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="%sworksheet+xml"/>' % (i, kind) for i in range(1, len(sheets) + 1)) + "</Types>")
    root = '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/></Relationships>' % (_PKG, _REL)
    book = '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (_NS, _REL, "".join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name[:31], {'"': "&quot;"}), i, i) for i, (name, _h, _r) in enumerate(sheets, start=1)))
    links = '<Relationships xmlns="%s">%s<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/></Relationships>' % (_PKG, "".join(
        '<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, _REL, i) for i in range(1, len(sheets) + 1)), len(sheets) + 1, _REL)

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zip_file:
        zip_file.writestr("[Content_Types].xml", types)
        zip_file.writestr("_rels/.rels", root)
        zip_file.writestr("xl/workbook.xml", book)
        zip_file.writestr("xl/_rels/workbook.xml.rels", links)
        zip_file.writestr("xl/styles.xml", _STYLES)
        for index, (_name, header, rows) in enumerate(sheets, start=1):
            zip_file.writestr("xl/worksheets/sheet%d.xml" % index, _sheet(header, rows))
    return out.getvalue()
