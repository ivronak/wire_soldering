# 4.1: GSTR-3B ka hisaab. Bikri wala hissa (3.1, 3.2) GSTR-1 (gstr1.build) se hi banta hai, taaki dono return kabhi alag na bolein.
# Kharid ka ITC Posted purchase bill aur debit note se. Sirf padhta hai, kuch nahi badalta. Screen: app/tally/gst3b.py.
# Bill jis mahine ki tareekh ka hai us return me; wo return "Filed" mark ho chuka ho to agle khule mahine me.
from datetime import datetime

from app.accounts import gstr1 as G
from app.accounts.autopost import SRC_PURCHASE, SRC_PURCHASE_RETURN
from app.accounts.gst_ledgers import gst_parts
from app.accounts.manual import MANUAL_SOURCE
from app.models import Ledger, PurchaseInvoice, PurchaseReturn, Voucher, VoucherEntry
from app.tax import calc_tax
from app.validators import GSTIN_RE

FILED_PREFIX = "gstr3b_filed_"                 # app_settings me, GSTR-1 jaisa hi "<UTC time>|<ARN>"
HEADS = ("igst", "cgst", "sgst")
MONEY = ("taxable",) + HEADS


def _empty():
    return dict.fromkeys(MONEY, 0)


def total(rows):
    out = {key: sum(row.get(key, 0) for row in rows) for key in MONEY}
    out["tax"] = sum(out[head] for head in HEADS)
    return out


# ---------------- Kharid ke document ----------------

def _voucher_times():
    """Do dict: {(source, id): voucher kab bana} aur {(source, id): ulta voucher kab bana}."""
    posted, reversed_at = {}, {}
    rows = Voucher.query.filter(Voucher.source_type.in_([SRC_PURCHASE, SRC_PURCHASE_RETURN])).order_by(Voucher.id).all()
    for voucher in rows:
        target = posted if voucher.reverses_voucher_id is None else reversed_at
        target.setdefault((voucher.source_type, voucher.source_id), voucher.created_at)
    return posted, reversed_at


def _doc(record, source, invoice, items, charges, times):
    # items = [(bill line, qty)]; HSN summary (saal ki report) ke liye maal ki detail bhi saath rakhte hain
    bill_lines = [getattr(row, "invoice_line", row) for row, _qty in items]          # debit note ki line -> bill ki line
    line_rates = [(row.taxable_amount, bill_line.tax_percent) for (row, _qty), bill_line in zip(items, bill_lines)]
    posted, reversed_at = times
    vendor, inter = invoice.vendor, invoice.tax_type == "inter"
    amounts = dict.fromkeys(HEADS, 0)
    for head, _rate, amount in gst_parts(inter, record.tax_total, line_rates, charges):
        amounts[head] += G.paise(amount)
    lines = calc_tax(line_rates, charges)["lines"]
    taxed = sum(G.paise(line["taxable"]) for line in lines if line["rate"])
    nil = sum(G.paise(line["taxable"]) for line in lines if not line["rate"])
    goods = []
    for (_row, qty), bill_line, line, (_value, rate) in zip(items, bill_lines, lines, line_rates):
        material, unit = bill_line.raw_material, bill_line.unit
        goods.append({"hsn": (material.hsn_code or "").strip(), "item": material.name, "uqc": G.UQC.get(unit.code.upper(), "OTH"),
                      "qty": qty, "rate": rate, "taxable": G.paise(line["taxable"])})

    is_debit = source == SRC_PURCHASE_RETURN
    key = (source, record.id)
    posted_at = None if record.status == "Draft" else (posted.get(key) or record.created_at or datetime.min)
    cancelled_at = None
    if record.status == "Cancelled":
        cancelled_at = reversed_at.get(key) or datetime.min
    return dict(amounts, source=source, id=record.id, kind="Debit note" if is_debit else "Purchase",
                no=record.pr_no if is_debit else record.pi_no, ref=invoice.vendor_invoice_no,
                date=record.return_date if is_debit else record.invoice_date, party=vendor.name,
                gstin=(vendor.gstin or "").strip().upper(), inter=inter, value=G.paise(record.total_amount),
                taxed=taxed, nil=nil, lines=goods, posted_at=posted_at, cancelled_at=cancelled_at)


def documents(end):
    """end tareekh tak ke saare purchase bill aur debit note (GSTR-2B milaan bhi yahi leta hai)."""
    times = _voucher_times()
    docs = []
    bills = PurchaseInvoice.query.filter(PurchaseInvoice.is_deleted == False, PurchaseInvoice.invoice_date <= end)    # noqa: E712
    for bill in bills.order_by(PurchaseInvoice.invoice_date, PurchaseInvoice.id):
        items = [(line, line.qty) for line in bill.lines]
        docs.append(_doc(bill, SRC_PURCHASE, bill, items, bill.charges_total if bill.gst_on_charges else 0, times))
    returns = PurchaseReturn.query.filter(PurchaseReturn.is_deleted == False, PurchaseReturn.return_date <= end)      # noqa: E712
    for ret in returns.order_by(PurchaseReturn.return_date, PurchaseReturn.id):
        items = [(line, line.qty) for line in ret.lines]
        docs.append(_doc(ret, SRC_PURCHASE_RETURN, ret.invoice, items, ret.charges_total if ret.gst_on_charges else 0, times))
    return docs


def _itc_problem(doc):
    if not doc["gstin"]:
        return "The vendor has no GSTIN, so this GST cannot be claimed."
    if not GSTIN_RE.match(doc["gstin"]):
        return "The vendor GSTIN is not valid."
    return None


def _entry(doc, sign, note, values, month):
    out = {"doc": doc, "note": note, "sign": sign, "month": month}
    out.update({key: sign * values.get(key, 0) for key in MONEY})
    out["tax"] = sum(out[head] for head in HEADS)
    return out


def purchases(months):
    """Return: {"itc": [...], "nil": [...], "problems": [(doc, wajah)]}. Debit note ghatata hai."""
    filed, wanted = G.filed_months(FILED_PREFIX), set(months)
    out = {"itc": [], "nil": [], "problems": []}

    def add(doc, sign, note, reported):
        has_tax = any(doc[head] for head in HEADS)
        if doc["nil"]:
            out["nil"].append(_entry(doc, sign, note, {"taxable": doc["nil"]}, reported))
        if has_tax and not _itc_problem(doc):
            out["itc"].append(_entry(doc, sign, note, dict(doc, taxable=doc["taxed"]), reported))

    for doc in documents(G.month_end(max(months))):
        month = (doc["date"].year, doc["date"].month)
        has_tax = any(doc[head] for head in HEADS)
        if doc["posted_at"] is None:
            if doc["cancelled_at"] is None and has_tax and month in wanted and month not in filed:
                out["problems"].append((doc, "Still a draft, so it is not posted."))
            continue
        reported = G._report_month(filed, doc["posted_at"], month)
        cancelled = doc["cancelled_at"]
        if cancelled is not None and (reported not in filed or cancelled <= filed[reported][0]):
            continue                                        # file hone se pehle cancel: kabhi gina hi nahi
        sign = -1 if doc["source"] == SRC_PURCHASE_RETURN else 1
        if reported in wanted:
            if has_tax and cancelled is None and _itc_problem(doc):
                out["problems"].append((doc, _itc_problem(doc)))
            add(doc, sign, "" if reported == month else "Entered after %s was filed." % G.month_label(month), reported)
        if cancelled is not None:
            amended = G._report_month(filed, cancelled, G.next_month(reported))
            if amended in wanted:
                add(doc, -sign, "Cancelled after %s was filed." % G.month_label(reported), amended)
    return out


# ---------------- Bikri (GSTR-1 ki entries se) ----------------

def outward(entries):
    """GSTR-1 ki entries ko 3B ke 3.1(a), 3.1(c) aur 3.2 me baanto."""
    taxable = [e for e in entries if e["section"] != "nil"]
    nil = [e for e in entries if e["section"] == "nil"]
    interstate = [e for e in taxable if e["doc"]["inter"] and not e["doc"]["gstin"]]
    states = {}
    for entry in interstate:
        row = states.setdefault(entry["doc"]["state"], {"state": entry["doc"]["state"], "taxable": 0, "igst": 0})
        row["taxable"] += entry["taxable"]
        row["igst"] += entry["igst"]
    return {"taxable": taxable, "nil": nil, "interstate": interstate, "states": [states[name] for name in sorted(states)]}


def manual_input_vouchers(date_from, date_to):
    """Haath ke voucher jisme Input GST ledger hai (jaise freight, bijli). Inka ITC apne aap nahi judta, alag dikhta hai."""
    rows = (VoucherEntry.query.join(Voucher, Voucher.id == VoucherEntry.voucher_id).join(Ledger, Ledger.id == VoucherEntry.ledger_id)
            .filter(Voucher.source_type == MANUAL_SOURCE, Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None),
                    Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to, Ledger.system_key.like("input%"))
            .order_by(Voucher.voucher_date, Voucher.id, VoucherEntry.id).all())
    out = {}
    for row in rows:
        item = out.setdefault(row.voucher_id, dict(dict.fromkeys(HEADS, 0), voucher=row.voucher))
        head = row.ledger.system_key.split("_")[1]
        item[head] += G.paise(row.amount) * (1 if row.side == "Dr" else -1)
    return list(out.values())
