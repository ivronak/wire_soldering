# 7.6 Cheque Register: voucher ke saath cheque number / date save karna aur register ki rows banana.
# Do jagah se cheque aate hain: (1) Tally screen ke Payment / Receipt / Contra voucher (table voucher_instruments),
# (2) ERP ki Receipt / Vendor Payment jinka payment mode "Cheque" jaisa hai (cheque number unke Reference me hota hai).
# Hisaab paise (integer) me, taaki float ka farak na aaye.
from datetime import date

from app.accounts.autopost import SRC_RECEIPT, SRC_VENDOR_PAYMENT
from app.accounts.posting import VoucherError, paise
from app.extensions import db
from app.models import Ledger, PaymentMode, SalesReceipt, Voucher, VoucherInstrument, VendorPayment

BANK_GROUP = "Bank Accounts"
CHEQUE_VOUCHERS = ("Payment", "Receipt", "Contra")


def is_bank(ledger):
    return ledger is not None and ledger.group is not None and ledger.group.name == BANK_GROUP


def save(voucher, bank_ledger_id, number, cheque_date):
    """Voucher ka cheque save / badlo / hatao. number khaali = cheque nahi (purani row hat jaati hai).
    Cheque sirf Payment / Receipt / Contra me, aur sirf Bank ledger par. Payment me wahi cheque number dobara nahi (hamari apni chequebook)."""
    number = (number or "").strip()
    row = VoucherInstrument.query.filter_by(voucher_id=voucher.id).first()
    if not number:
        if row is not None:
            db.session.delete(row)
        return
    if voucher.voucher_type not in CHEQUE_VOUCHERS:
        raise VoucherError("Cheque details can only be added to Payment, Receipt and Contra vouchers.")
    if len(number) > 20:
        raise VoucherError("The cheque number can be at most 20 characters.")
    bank = db.session.get(Ledger, bank_ledger_id or 0)
    if not is_bank(bank):
        raise VoucherError("Cheque details need a Bank ledger as the Account.")
    if voucher.voucher_type == "Payment":
        clash = (VoucherInstrument.query.join(Voucher, Voucher.id == VoucherInstrument.voucher_id)
                 .filter(VoucherInstrument.ledger_id == bank.id, VoucherInstrument.instrument_no == number, Voucher.voucher_type == "Payment",
                         Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None), Voucher.id != voucher.id).first())
        if clash is not None:
            raise VoucherError("Cheque no. %s of %s is already used in voucher %s." % (number, bank.name, clash.voucher.voucher_no))
    if row is None:
        row = VoucherInstrument(voucher_id=voucher.id)
        db.session.add(row)
    row.ledger_id, row.instrument_no, row.instrument_date = bank.id, number, cheque_date


def for_form(voucher):
    # Alter screen ke liye: {"no": "...", "date": "2026-12-20" ya ""}
    row = voucher.instrument
    if row is None:
        return {"no": "", "date": ""}
    return {"no": row.instrument_no, "date": row.instrument_date.isoformat() if row.instrument_date else ""}


def _tally_rows(date_from, date_to, ledger_id):
    query = (db.session.query(VoucherInstrument, Voucher).join(Voucher, Voucher.id == VoucherInstrument.voucher_id)
             .filter(Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to, Voucher.status != "Deleted", Voucher.reverses_voucher_id.is_(None)))
    if ledger_id:
        query = query.filter(VoucherInstrument.ledger_id == ledger_id)
    out = []
    for inst, v in query.order_by(Voucher.voucher_date, Voucher.id).all():
        mine = [e for e in v.entries if e.ledger_id == inst.ledger_id]
        # Particulars: bank ke saamne wali pehli line (Payment / Receipt me party); Contra me doosra bank
        other = next((e for e in v.entries if e.ledger_id != inst.ledger_id), None)
        out.append({"date": v.voucher_date, "particulars": other.ledger.name if other else "", "bank": inst.ledger.name, "vtype": v.voucher_type, "vno": v.voucher_no,
                    "chq_no": inst.instrument_no, "chq_date": inst.instrument_date or v.voucher_date,
                    "dr": sum(paise(e.amount) for e in mine if e.side == "Dr"), "cr": sum(paise(e.amount) for e in mine if e.side == "Cr"),
                    "cancelled": v.status == "Reversed", "voucher": v})
    return out


def _erp_rows(date_from, date_to, ledger_id):
    # ERP ki Receipt / Payment jinka mode "Cheque" jaisa hai (master ka naam dekhte hain, koi fixed id nahi)
    mode_ids = [m.id for m in PaymentMode.query.filter(PaymentMode.is_deleted == False, PaymentMode.name.ilike("%cheque%")).all()]       # noqa: E712
    if not mode_ids:
        return []
    out = []
    for model, src, kind in ((SalesReceipt, SRC_RECEIPT, "Receipt"), (VendorPayment, SRC_VENDOR_PAYMENT, "Payment")):
        date_col = model.receipt_date if kind == "Receipt" else model.payment_date
        query = model.query.filter(model.is_deleted == False, model.payment_mode_id.in_(mode_ids), date_col >= date_from, date_col <= date_to)       # noqa: E712
        for doc in query.order_by(date_col, model.id).all():
            mode_ledger = doc.payment_mode.ledger
            if ledger_id and (mode_ledger is None or mode_ledger.id != ledger_id):
                continue
            voucher = Voucher.query.filter_by(source_type=src, source_id=doc.id).filter(Voucher.reverses_voucher_id.is_(None)).first()
            party = doc.customer.name if kind == "Receipt" else doc.vendor.name
            cents = paise(doc.amount)
            day = doc.receipt_date if kind == "Receipt" else doc.payment_date
            out.append({"date": day, "particulars": party, "bank": mode_ledger.name if mode_ledger else "", "vtype": kind, "vno": voucher.voucher_no if voucher else (doc.receipt_no if kind == "Receipt" else doc.payment_no),
                        "chq_no": doc.reference or "", "chq_date": day, "dr": cents if kind == "Receipt" else 0, "cr": cents if kind == "Payment" else 0,
                        "cancelled": doc.status != "Posted", "voucher": voucher})
    return out


def register(date_from, date_to, ledger_id=None):
    """Cheque Register ki lines (date se), aur jod: (rows, dr_total, cr_total) paise me. Cancel hue cheque dikhte hain par jod me nahi."""
    rows = sorted(_tally_rows(date_from, date_to, ledger_id) + _erp_rows(date_from, date_to, ledger_id), key=lambda r: (r["date"], r["vno"]))
    live = [r for r in rows if not r["cancelled"]]
    return rows, sum(r["dr"] for r in live), sum(r["cr"] for r in live)


def banks():
    # Bank ledgers (Alt+B picker ke liye)
    return [l for l in Ledger.query.filter_by(is_active=True).order_by(Ledger.name).all() if is_bank(l)]


def post_dated(row, today=None):
    # Cheque ki date aaj se aage = post-dated
    return row["chq_date"] > (today or date.today())
