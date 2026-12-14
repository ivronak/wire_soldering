# 3.2: GSTR-1 ka hisaab. Sales invoice aur credit note (SalesReturn) se, ledger posting wale hi GST tukde (gst_ledgers.gst_parts).
# Sirf padhta hai; bill / voucher kuch nahi badalta. Screen: app/tally/gst.py. HSN / Document summary aur JSON (3.3-3.5) isi ko use karenge.
# "Mark as Filed" ke baad us mahine me hua badlav (bill cancel / purani tareekh ka naya bill) agle bina-file mahine me dikhta hai.
from datetime import date, datetime, timedelta

from app.accounts.autopost import SRC_INVOICE, SRC_RETURN
from app.accounts.gst_ledgers import gst_parts
from app.accounts.manual import MANUAL_SOURCE
from app.extensions import db
from app.models import AppSetting, Ledger, SalesInvoice, SalesReturn, State, Voucher, VoucherEntry
from app.tax import calc_tax
from app.validators import GSTIN_RE

FILED_PREFIX = "gstr1_filed_"                  # app_settings: gstr1_filed_2026-12 = "<UTC time>|<ARN>"
B2CL_NEW_FROM = date(2024, 8, 1)               # is din se B2C Large ki seema 2.5 lakh se ghat kar 1 lakh

SECTIONS = [
    ("b2b", "B2B Invoices - 4A, 4B, 4C, 6B, 6C"),
    ("b2cl", "B2C (Large) Invoices - 5A, 5B"),
    ("exports", "Exports Invoices - 6A"),
    ("cdnr", "Credit/Debit Notes (Registered) - 9B"),
    ("cdnur", "Credit/Debit Notes (Unregistered) - 9B"),
    ("b2b_amend", "Amended B2B Invoices - 9A"),
    ("b2cl_amend", "Amended B2C (Large) Invoices - 9A"),
    ("exports_amend", "Amended Exports Invoices - 9A"),
    ("cdnr_amend", "Amended Credit/Debit Notes (Registered) - 9C"),
    ("cdnur_amend", "Amended Credit/Debit Notes (Unregistered) - 9C"),
    ("b2cs", "B2C (Small) Invoices - 7"),
    ("nil", "Nil Rated Invoices - 8A, 8B, 8C, 8D"),
    ("b2cs_amend", "Amendment to B2C (Small) - 10"),
]
AMOUNT_KEYS = ("taxable", "igst", "cgst", "sgst", "tax", "amount")


def paise(value):
    return int(round((value or 0) * 100))


# Unit master ka code -> GST portal ka UQC (sarkari code list). Jo unit yahan na ho wo "OTH" (screen par dikhta hai).
UQC = {"KG": "KGS", "KGS": "KGS", "GM": "GMS", "GMS": "GMS", "PCS": "PCS", "NOS": "NOS", "MTR": "MTR", "BOX": "BOX", "ROLL": "ROL", "SET": "SET", "LTR": "LTR"}


# ---------------- Mahina ----------------

def next_month(month):
    year, number = month
    return (year + 1, 1) if number == 12 else (year, number + 1)


def month_end(month):
    year, number = next_month(month)
    return date(year, number, 1) - timedelta(days=1)


def month_key(month):
    return "%04d-%02d" % month


def month_label(month):
    return date(month[0], month[1], 1).strftime("%B %Y")


def filed_months(prefix=FILED_PREFIX):
    """{(saal, mahina): (file mark karne ka UTC time, ARN)}. Khaali value = mark hata diya gaya. prefix: GSTR-1 ya GSTR-3B."""
    out = {}
    for row in AppSetting.query.filter(AppSetting.key.like(prefix + "%")).all():
        if not row.value:
            continue
        year, number = row.key[len(prefix):].split("-")
        stamp, _bar, arn = row.value.partition("|")
        out[(int(year), int(number))] = (datetime.fromisoformat(stamp), arn)
    return out


def set_filed(month, stamp, arn="", prefix=FILED_PREFIX):
    # stamp None = mark hatao (row rehti hai, value khaali)
    key = prefix + month_key(month)
    row = AppSetting.query.filter_by(key=key).first()
    if row is None:
        row = AppSetting(key=key)
        db.session.add(row)
    row.value = "%s|%s" % (stamp.isoformat(timespec="seconds"), arn) if stamp else ""


def _report_month(filed, at, month):
    # Jo cheez "at" time par hui, wo "month" se shuru karke pehle aise mahine ki return me jaati hai jo tab tak file nahi hua tha
    while month in filed and filed[month][0].replace(microsecond=0) < at.replace(microsecond=0):
        month = next_month(month)
    return month


# ---------------- Documents ----------------

def _slabs(inter, tax_total, line_rates, charges_net=0):
    # Rate-wise taxable + IGST / CGST / SGST (paise). Jod hamesha document ke tax_total ke barabar, ledger posting jaisa hi.
    by_rate = calc_tax(line_rates, charges_net)["by_rate"]
    slabs = {rate: {"rate": rate, "taxable": paise(v["taxable"]), "igst": 0, "cgst": 0, "sgst": 0} for rate, v in by_rate.items()}
    for head, rate, amount in gst_parts(inter, tax_total, line_rates, charges_net):
        if not paise(amount):
            continue
        full = rate if rate is None or head == "igst" else rate * 2
        slab = slabs.setdefault(full, {"rate": full or 0, "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0})
        slab[head] += paise(amount)
    return [slabs[key] for key in sorted(slabs, key=lambda rate: rate or 0)]


def _rate_of(line):
    return line.tax_rate.rate_percent if line.tax_rate else 0


def _lines(rows, charges_net=0):
    # rows = [(product, qty, tax se pehle ki value, GST %)]. HSN Summary ke liye; charges ka hissa har line ki taxable me (bill jaisa hi)
    calc = calc_tax([(net, rate) for _product, _qty, net, rate in rows], charges_net)["lines"]
    out = []
    for (product, qty, _net, rate), line in zip(rows, calc):
        unit = product.base_unit.code.upper() if product.base_unit else ""
        out.append({"hsn": (product.hsn_code or "").strip(), "item": product.name, "uqc": UQC.get(unit, "OTH"), "qty": qty, "rate": rate, "taxable": paise(line["taxable"])})
    return out


def _party(invoice):
    # Bill ke din ki copy (Tally se bane bill) ho to wahi, warna customer master
    customer, saved = invoice.quotation.customer, invoice.party_details or {}
    gstin = saved.get("gstin") if "gstin" in saved else customer.gstin
    state = saved.get("state") or (customer.state.name if customer.state else "")
    return customer.name, (gstin or "").strip().upper(), state


def _invoice_doc(invoice, state_codes):
    party, gstin, state = _party(invoice)
    # Waiting approval wala (ya wahin se cancel hua) kabhi post nahi hua: posted_at None
    posted = None if (invoice.has_loss and invoice.loss_approved_at is None) else (invoice.loss_approved_at or invoice.created_at or datetime.min)
    cancelled = (invoice.cancelled_at or datetime.min) if invoice.status == "Cancelled" else None
    return {"kind": "invoice", "source": SRC_INVOICE, "id": invoice.id, "no": invoice.invoice_no, "date": invoice.invoice_date,
            "type": invoice.sales_type.name if invoice.sales_type else "Sales", "party": party, "gstin": gstin, "state": state,
            "state_code": state_codes.get(state, ""), "inter": invoice.tax_type == "inter", "value": paise(invoice.total_amount),
            "slabs": _slabs(invoice.tax_type == "inter", invoice.tax_total, [(l.net_value, _rate_of(l)) for l in invoice.lines], invoice.charges_total),
            "lines": _lines([(l.product, l.qty, l.net_value, _rate_of(l)) for l in invoice.lines], invoice.charges_total),
            "posted_at": posted, "cancelled_at": cancelled, "original": None}


def _credit_doc(ret, original):
    return dict(original, kind="credit", source=SRC_RETURN, id=ret.id, no=ret.return_no, date=ret.return_date, type="Credit note", value=paise(ret.total_amount),
                slabs=_slabs(original["inter"], ret.tax_total, [(g["net"], _rate_of(g["invoice_line"])) for g in ret.groups]),
                lines=_lines([(g["invoice_line"].product, g["qty"], g["net"], _rate_of(g["invoice_line"])) for g in ret.groups]),
                posted_at=ret.created_at or datetime.min,cancelled_at=(ret.cancelled_at or datetime.min) if ret.status == "Cancelled" else None,
                original=original)


def b2cl_limit(day):
    return (100000 if day >= B2CL_NEW_FROM else 250000) * 100


def _category(doc):
    base = doc["original"] or doc
    is_note = doc["original"] is not None
    if base["gstin"]:
        return "cdnr" if is_note else "b2b"
    if base["inter"] and base["value"] > b2cl_limit(base["date"]):
        return "cdnur" if is_note else "b2cl"
    return "b2cs"


def _problem(doc, company_code):
    # Tally ka "Uncertain (correction needed)": aisa document return me nahi ginte
    if doc["gstin"] and not GSTIN_RE.match(doc["gstin"]):
        return "The party GSTIN is not valid."
    if not doc["state_code"]:
        return "The party has no State."
    if doc["gstin"] and doc["gstin"][:2] != doc["state_code"]:
        return "The party GSTIN does not match the party's State."
    if company_code and doc["inter"] != (doc["state_code"] != company_code):
        return "IGST or CGST + SGST does not match the place of supply."
    return None


def _entries(doc, month, amend, note):
    # Ek document ki return wali lines. Credit note ghatata hai; cancel ka amendment pehle wale asar ko ulta karta hai.
    sign = (-1 if doc["kind"] == "credit" else 1) * (-1 if amend else 1)
    category = _category(doc) + ("_amend" if amend else "")
    taxed = [s for s in doc["slabs"] if s["rate"]]
    nil = [s for s in doc["slabs"] if not s["rate"] and (s["taxable"] or s["igst"] or s["cgst"] or s["sgst"])]
    out = []
    for section, slabs in ((category, taxed), ("nil", nil)):
        if not slabs:
            continue
        entry = {"section": section, "doc": doc, "month": month, "note": note, "sign": sign,
                 "slabs": [dict(rate=s["rate"], **{k: sign * s[k] for k in ("taxable", "igst", "cgst", "sgst")}) for s in slabs]}
        for key in ("taxable", "igst", "cgst", "sgst"):
            entry[key] = sum(s[key] for s in entry["slabs"])
        entry["tax"] = entry["igst"] + entry["cgst"] + entry["sgst"]
        entry["amount"] = entry["taxable"] + entry["tax"]
        out.append(entry)
    return out


def build(months, company_code=""):
    """months = dekhe ja rahe mahine [(saal, mahina)]. company_code = company ke State ka GST code.
    Return: {"entries": [...], "problems": [(doc, wajah)], "filed": filed_months()}"""
    filed, wanted, end = filed_months(), set(months), month_end(max(months))
    state_codes = {s.name: s.gst_state_code for s in State.query.all()}
    invoices = SalesInvoice.query.filter(SalesInvoice.is_deleted == False, SalesInvoice.invoice_date <= end).order_by(SalesInvoice.invoice_date, SalesInvoice.id).all()  # noqa: E712
    returns = SalesReturn.query.filter(SalesReturn.is_deleted == False, SalesReturn.return_date <= end).order_by(SalesReturn.return_date, SalesReturn.id).all()      # noqa: E712
    by_id = {i.id: _invoice_doc(i, state_codes) for i in invoices}
    docs = list(by_id.values()) + [_credit_doc(r, by_id.get(r.invoice_id) or _invoice_doc(r.invoice, state_codes)) for r in returns]

    entries, problems = [], []
    for doc in docs:
        month = (doc["date"].year, doc["date"].month)
        if doc["posted_at"] is None:
            if doc["cancelled_at"] is None and month in wanted and month not in filed:
                problems.append((doc, "Waiting for the Owner's approval, so it is not posted."))
            continue
        reported = _report_month(filed, doc["posted_at"], month)
        cancelled = doc["cancelled_at"]
        if cancelled is not None and (reported not in filed or cancelled <= filed[reported][0]):
            continue                                           # return file hone se pehle cancel: kabhi report hi nahi hua
        problem = _problem(doc, company_code)
        if problem:
            if reported in wanted and cancelled is None:
                problems.append((doc, problem))
            continue
        if reported in wanted:
            note = "" if reported == month else "Entered after %s was filed." % month_label(month)
            entries.extend(_entries(doc, reported, False, note))
        if cancelled is not None:
            amended = _report_month(filed, cancelled, next_month(reported))
            if amended in wanted:
                entries.extend(_entries(doc, amended, True, "Cancelled after %s was filed." % month_label(reported)))
    return {"entries": entries, "problems": problems, "filed": filed}


def totals(entries):
    out = {key: sum(e[key] for e in entries) for key in AMOUNT_KEYS}
    out["count"] = len({(e["doc"]["source"], e["doc"]["id"]) for e in entries})
    return out


def rate_wise(entries):
    # B2C Small (table 7) portal par bill-wise nahi, State + rate ke jod se jaata hai
    rows = {}
    for entry in entries:
        for slab in entry["slabs"]:
            row = rows.setdefault((entry["doc"]["state"], slab["rate"]), {"state": entry["doc"]["state"], "rate": slab["rate"], "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0})
            for key in ("taxable", "igst", "cgst", "sgst"):
                row[key] += slab[key]
    return [rows[key] for key in sorted(rows)]


def _hsn_parts(entry):
    # Entry ke har rate-slab ko us rate ki lines me value ke anupaat me baanto; aakhri line ko "baaki", taaki HSN ka jod = return ka jod
    for slab in entry["slabs"]:
        lines = [l for l in entry["doc"]["lines"] if abs(l["rate"] - slab["rate"]) < 0.001] or entry["doc"]["lines"]
        weight = sum(l["taxable"] for l in lines)
        given = dict.fromkeys(("taxable", "igst", "cgst", "sgst"), 0)
        for index, line in enumerate(lines):
            part = {}
            for key in given:
                part[key] = slab[key] - given[key] if index == len(lines) - 1 else (int(round(slab[key] * line["taxable"] / weight)) if weight else 0)
                given[key] += part[key]
            yield line, slab["rate"], entry["sign"] * line["qty"], part


def hsn_summary(entries):
    """3.3, Table 12: B2B / B2C alag, har HSN + UQC + rate ki ek line. Har line apne bill ("docs") saath rakhti hai."""
    rows = {}
    for entry in entries:
        kind = "b2b" if (entry["doc"]["original"] or entry["doc"])["gstin"] else "b2c"
        for line, rate, qty, part in _hsn_parts(entry):
            row = rows.setdefault((kind, line["hsn"], line["uqc"], rate),
                                  {"kind": kind, "hsn": line["hsn"], "uqc": line["uqc"], "rate": rate, "items": [], "docs": [], "qty": 0.0,
                                   "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0})
            if line["item"] not in row["items"]:
                row["items"].append(line["item"])
            row["qty"] = round(row["qty"] + qty, 4)
            for key, value in part.items():
                row[key] += value
            row["docs"].append(dict(part, entry=entry, item=line["item"], qty=qty, tax=part["igst"] + part["cgst"] + part["sgst"]))
    out = [rows[key] for key in sorted(rows)]
    for row in out:
        row["tax"] = row["igst"] + row["cgst"] + row["sgst"]
        row["amount"] = row["taxable"] + row["tax"]
        row["hsn_ok"] = row["hsn"].isdigit() and len(row["hsn"]) >= 4
    return out


def document_summary(months):
    """3.4, Table 13: har number series (INV-2026, CS-2026, CN-2026) kahan se kahan tak, kitne bane, kitne cancel.
    Cancel aur Waiting approval wale bhi ginte hain (number use ho chuka). File hue mahine me jaisa file hua tha waisa hi."""
    filed, wanted, end = filed_months(), set(months), month_end(max(months))
    sources = ((1, "Invoices for outward supply", SRC_INVOICE, SalesInvoice, "invoice_no", "invoice_date"),
               (2, "Credit Note", SRC_RETURN, SalesReturn, "return_no", "return_date"))
    series = {}
    for order, nature, source, model, number_field, date_field in sources:
        for record in model.query.filter(getattr(model, date_field) <= end).all():
            day, number = getattr(record, date_field), getattr(record, number_field)
            reported = _report_month(filed, record.created_at or datetime.min, (day.year, day.month))
            if reported not in wanted:
                continue
            prefix, _dash, tail = number.rpartition("-")
            cancelled = record.is_deleted
            if record.status == "Cancelled":
                cancelled = cancelled or reported not in filed or (record.cancelled_at or datetime.min) <= filed[reported][0]
            party = record.quotation.customer.name if source == SRC_INVOICE else record.customer.name
            row = series.setdefault((order, prefix), {"nature": nature, "series": prefix or number, "docs": []})
            row["docs"].append({"no": number, "seq": int(tail) if tail.isdigit() else None, "width": len(tail), "date": day, "party": party, "source": source,
                                "id": record.id, "amount": paise(record.total_amount), "cancelled": cancelled, "waiting": record.status == "Waiting approval"})
    out = []
    for key in sorted(series):
        row = series[key]
        docs = row["docs"] = sorted(row["docs"], key=lambda d: (d["seq"] or 0, d["no"]))
        numbers = {d["seq"] for d in docs if d["seq"] is not None}
        gaps = sorted(set(range(min(numbers), max(numbers) + 1)) - numbers) if numbers else []
        row.update(first=docs[0]["no"], last=docs[-1]["no"], count=len(docs), cancelled=sum(1 for d in docs if d["cancelled"]),
                   waiting=sum(1 for d in docs if d["waiting"] and not d["cancelled"]),
                   gaps=["%s-%0*d" % (row["series"], docs[0]["width"], n) for n in gaps])     # doosre mahine ki tareekh wale number
        row["net"] = row["count"] - row["cancelled"]
        out.append(row)
    return out


def manual_tax_vouchers(date_from, date_to):
    # Haath ke voucher jo Output GST ledger chhute hain: ye return me nahi aate, accountant ko dikhana zaroori
    return (Voucher.query.join(VoucherEntry, VoucherEntry.voucher_id == Voucher.id).join(Ledger, Ledger.id == VoucherEntry.ledger_id)
            .filter(Voucher.source_type == MANUAL_SOURCE, Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None),
                    Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to, Ledger.system_key.like("output%"))
            .distinct().order_by(Voucher.voucher_date, Voucher.id).all())


def document_voucher(doc):
    return Voucher.query.filter(Voucher.source_type == doc["source"], Voucher.source_id == doc["id"], Voucher.reverses_voucher_id.is_(None)).order_by(Voucher.id.desc()).first()
