# 4.2: GSTR-2B milaan. Portal ki 2B file (JSON ya uska zip) padhna aur purchase bill / debit note se milana.
# Sirf file ki list alag table (gstr2b_files) me rakhte hain; bill kuch nahi badalte. Screen: app/tally/gst2b.py.
# Dhyan: GSTN ka official schema nahi mila, field naam public documentation se hain. Jo file samajh na aaye use
# mana karte hain (chupchaap zero nahi maante).
import io
import json
import re
import zipfile
from datetime import date, datetime

from app.accounts import gstr1 as G
from app.accounts import gstr3b as B
from app.models import Gstr2bFile
from app.validators import GSTIN_RE

MAX_JSON = 20 * 1024 * 1024
TOLERANCE = 100          # paise: 1 rupaye tak ka round-off farak chalta hai
MAX_GAP = 180            # din: isse zyada door tareekh wala same number alag bill hai
HEADS = ("igst", "cgst", "sgst")
MONEY = ("taxable",) + HEADS
FILE_KEYS = {"taxable": ("txval",), "igst": ("igst", "iamt"), "cgst": ("cgst", "camt"), "sgst": ("sgst", "samt")}
SECTIONS = ("b2b", "b2ba", "cdnr", "cdnra")
NOT_2B = "This does not look like a GSTR-2B file from the GST portal."


class FileError(Exception):
    pass


# ---------------- File padhna ----------------

def _json_parts(content):
    if not zipfile.is_zipfile(io.BytesIO(content)):
        return [content]
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            found = [info for info in archive.infolist() if info.filename.lower().endswith(".json")]
            if not found:
                raise FileError("The zip file has no JSON file in it.")
            if sum(info.file_size for info in found) > MAX_JSON:
                raise FileError("The file is too big.")
            return [archive.read(info) for info in found]
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise FileError("The zip file could not be opened.")


def _paise(value):
    try:
        return int(round(float(value or 0) * 100))
    except (TypeError, ValueError, OverflowError):
        raise FileError("An amount in the file is not a number.")


def _money(row):
    # Raqam bill par seedhi ho sakti hai, ya "items" / "itms" (rate-wise) me
    parts = [row] if "txval" in row else [item.get("itm_det", item) for item in row.get("items") or row.get("itms") or []]
    if not any("txval" in part for part in parts):
        raise FileError("A bill in the file has no taxable value. " + NOT_2B)
    return {name: sum(_paise(part.get(key)) for part in parts for key in keys) for name, keys in FILE_KEYS.items()}


def _date_text(value):
    for pattern in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(value), pattern).date().isoformat()
        except ValueError:
            pass
    raise FileError("A date in the file could not be read.")


def _documents(docdata):
    out = []
    for section in SECTIONS:
        is_note = section.startswith("cdn")
        for supplier in docdata.get(section) or []:
            gstin = str(supplier.get("ctin") or "").strip().upper()
            if not GSTIN_RE.match(gstin):
                raise FileError("A supplier in the file has no proper GSTIN. " + NOT_2B)
            for row in supplier.get("nt" if is_note else "inv") or []:
                number = str((row.get("ntnum") or row.get("nt_num")) if is_note else row.get("inum") or "").strip()
                if not number:
                    raise FileError("A bill in the file has no number. " + NOT_2B)
                kind = "bill"
                if is_note:
                    kind = "debit" if str(row.get("typ") or row.get("ntty") or "C").upper().startswith("D") else "credit"
                doc = {"kind": kind, "gstin": gstin, "name": str(supplier.get("trdnm") or gstin)[:100], "no": number[:50],
                       "date": _date_text(row.get("dt") or row.get("idt")),
                       "orig": str((row.get("ontnum") if is_note else row.get("oinum")) or "")[:50] if section.endswith("a") else "",
                       "itc": str(row.get("itcavl") or row.get("itc_avl") or "Y").upper() != "N",
                       "reason": str(row.get("rsn") or "")[:100], "value": _paise(row.get("val"))}
                doc.update(_money(row))
                out.append(doc)
    return out


def parse(content):
    """Return: {"gstin", "period" (mahine ki 1 tareekh), "docs", "other"}. Galat file par FileError."""
    heads, docs, other = set(), [], 0
    for part in _json_parts(content):
        try:
            loaded = json.loads(part.decode("utf-8-sig"))
            root = loaded.get("data", loaded)
            docdata, gstin, period = root["docdata"], str(root.get("gstin") or "").strip().upper(), str(root["rtnprd"])
            if not re.fullmatch(r"(0[1-9]|1[0-2])20\d\d", period):
                raise FileError(NOT_2B)
            heads.add((gstin, date(int(period[2:]), int(period[:2]), 1)))
            docs.extend(_documents(docdata))
            other += sum(len(rows) for name, rows in docdata.items() if name not in SECTIONS and isinstance(rows, list))
        except FileError:
            raise
        except (UnicodeDecodeError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise FileError(NOT_2B)
    if len(heads) != 1:
        raise FileError("The files in the zip are for different months or GSTINs.")
    gstin, period = heads.pop()
    return {"gstin": gstin, "period": period, "docs": docs, "other": other}


# ---------------- Milaan ----------------

def number_key(number):
    # "SM/2026/0022" aur "sm-2026-22" ek hi bill: nishan hatao, har number ke aage ke zero hatao
    parts = re.findall(r"[A-Z]+|\d+", (number or "").upper())
    return "".join((part.lstrip("0") or "0") if part.isdigit() else part for part in parts)


def _rupees(paise):
    return "{:,.2f}".format(paise / 100)


def differences(book, portal):
    out = ["%s: books %s, 2B %s" % (head.upper(), _rupees(book[head]), _rupees(portal[head]))
           for head in HEADS if abs(book[head] - portal[head]) > TOLERANCE]
    # 0% wali line supplier ke bill me taxable ke saath bhi ho sakti hai, alag bhi: dono me se koi mile to theek
    if all(abs(portal["taxable"] - value) > TOLERANCE for value in (book["taxed"], book["taxed"] + book["nil"])):
        out.append("Taxable value: books %s, 2B %s" % (_rupees(book["taxed"] + book["nil"]), _rupees(portal["taxable"])))
    return out


def files():
    return Gstr2bFile.query.filter_by(is_deleted=False).order_by(Gstr2bFile.period, Gstr2bFile.id).all()


def _portal_docs(uploaded):
    out = []
    for item in uploaded:
        for doc in item.docs:
            if doc["orig"]:       # amendment: purana bill hata kar naya
                old = number_key(doc["orig"])
                out = [d for d in out if not (d["gstin"] == doc["gstin"] and d["kind"] == doc["kind"] and number_key(d["no"]) == old)]
            out.append(dict(doc, period=item.period, day=date.fromisoformat(doc["date"])))
    return out


def _book_docs(end):
    # Sirf wahi jo 2B me aa sakte hain: posted, cancel nahi, GSTIN wale vendor ke, GST wale
    return [doc for doc in B.documents(end)
            if doc["posted_at"] is not None and doc["cancelled_at"] is None and GSTIN_RE.match(doc["gstin"]) and any(doc[h] for h in HEADS)]


def _closest(candidates, day):
    near = [doc for doc in candidates if abs((doc["date"] - day).days) <= MAX_GAP]
    return min(near, key=lambda doc: (abs((doc["date"] - day).days), doc["id"])) if near else None


def reconcile(uploaded, end):
    """Saari chalu 2B files ko saari kharid se milao. Return: rows [{"status", "book", "portal", "why"}].
    status: matched / mismatch / noitc (2B kehta hai ITC nahi) / portal (sirf 2B me) / books (sirf books me)."""
    portal, books = _portal_docs(uploaded), _book_docs(end)
    free = {(doc["source"], doc["id"]): doc for doc in books}
    found = {}

    def take(index, book, why):
        del free[(book["source"], book["id"])]
        found[index] = (book, why)

    def unused(gstin, debit_note):
        return [b for b in free.values() if b["gstin"] == gstin and (b["kind"] == "Debit note") == debit_note]

    # 1) Supplier GSTIN + bill number
    for index, doc in enumerate(portal):
        if doc["kind"] == "credit":
            continue
        same = [b for b in unused(doc["gstin"], False) if number_key(b["ref"]) == number_key(doc["no"])]
        book = _closest(same, doc["day"])
        if book:
            take(index, book, differences(book, doc))
    # 2) Number galat likha ho: wahi GSTIN, tareekh aur raqam
    for index, doc in enumerate(portal):
        if doc["kind"] == "credit" or index in found:
            continue
        same = [b for b in unused(doc["gstin"], False) if b["date"] == doc["day"] and not differences(b, doc)]
        if same:
            take(index, same[0], ["Bill number: books %s, 2B %s" % (same[0]["ref"], doc["no"])])
    # 3) Credit note: supplier ka apna number hum nahi rakhte, isliye GSTIN + raqam (hamare debit note se)
    for index, doc in enumerate(portal):
        if doc["kind"] != "credit":
            continue
        book = _closest([b for b in unused(doc["gstin"], True) if not differences(b, doc)], doc["day"])
        if book:
            take(index, book, [])

    rows = []
    for index, doc in enumerate(portal):
        book, why = found.get(index, (None, []))
        if not doc["itc"]:
            status = "noitc"
        elif book is None:
            status = "portal"
        else:
            status = "mismatch" if why else "matched"
        rows.append({"status": status, "book": book, "portal": doc, "why": why})
    rows.extend({"status": "books", "book": book, "portal": None, "why": []} for book in free.values())
    return rows


def amounts(row):
    """Ek line ki raqam (sirf books wali line me books ki, baaki me 2B ki). Credit / debit note ghatata hai."""
    if row["portal"] is None:
        doc, sign = row["book"], -1 if row["book"]["kind"] == "Debit note" else 1
        out = {key: sign * doc[key] for key in HEADS}
        out["taxable"] = sign * (doc["taxed"] + doc["nil"])
    else:
        doc, sign = row["portal"], -1 if row["portal"]["kind"] == "credit" else 1
        out = {key: sign * doc[key] for key in MONEY}
    out["tax"] = sum(out[head] for head in HEADS)
    return out


def total(rows):
    out = {key: sum(row["money"][key] for row in rows) for key in MONEY + ("tax",)}
    out["count"] = len(rows)
    return out


def month_rows(months):
    """Dekhe ja rahe mahino ka milaan. Return: {"rows", "files" (in mahino ki), "missing" (jin mahino ki file nahi)}."""
    uploaded = files()
    wanted = {date(year, month, 1) for year, month in months}
    mine = [item for item in uploaded if item.period in wanted]
    missing = [m for m in months if date(m[0], m[1], 1) not in {item.period for item in mine}]
    rows = []
    if mine:
        first, end = uploaded[0].period, G.month_end(max(months))
        for row in reconcile(uploaded, date.max):
            if row["portal"] is not None:
                if row["portal"]["period"] not in wanted:
                    continue
            # "Sirf books me": pehli upload wale mahine se dekhe gaye mahine tak ke bill; us mahine ki file ho tabhi
            elif missing or not (first <= row["book"]["date"] <= end):
                continue
            row["money"] = amounts(row)
            rows.append(row)
    return {"rows": rows, "files": mine, "missing": missing}
