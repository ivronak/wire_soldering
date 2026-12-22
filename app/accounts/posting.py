# Accounts A1: voucher banane ka EK hi raasta (aage ke steps me sales / purchase / receipt sab yahin se post honge).
# Rules: kam se kam 2 lines, har amount plus, ledger active, aur Sum(Dr) = Sum(Cr) paise tak (rounding se bachne ke liye paise = integer me tolte hain).
# Voucher / entries kabhi edit-delete nahi (models.py listener rokta hai) — galti ho to reverse_voucher() ulta voucher banata hai.
# Ledger.current_balance ko ye file chhoti nahi: A3 / A4 me jab har module yahin se post karega tab wo entries se aayega.
import json
from datetime import date

from app.accounts.fy import fy_label
from app.extensions import db
from app.models import ALTER_FLAG, Ledger, Voucher, VoucherEditLog, VoucherEntry

VOUCHER_TYPES = {
    "Sales": "SV", "Receipt": "RV", "Payment": "PV", "Purchase": "PU",
    "Journal": "JV", "Contra": "CV", "Credit note": "CN", "Debit note": "DN", "Opening": "OP",
}


class VoucherError(ValueError):
    """Voucher galat hai (balance nahi, ledger band, amount galat...) — message seedha user ko dikha sakte hain."""


def paise(amount):
    return int(round(float(amount) * 100))


def system_ledger(key):
    # Auto-posting system ledger ko system_key se dhundhti hai (naam badle to bhi chale)
    ledger = Ledger.query.filter_by(system_key=key).first()
    if ledger is None:
        raise VoucherError("System ledger '%s' is missing from the chart of accounts." % key)
    return ledger


def next_voucher_number(voucher_type, voucher_date):
    """Tally jaisa: us voucher type ka us financial year me agla number. Returns (fy, seq, voucher_no).
    voucher_no = 'PV/26-27/0014' (type + FY + number) — poore system me unique rehta hai."""
    fy = fy_label(voucher_date)
    last = db.session.query(db.func.max(Voucher.seq)).filter(Voucher.voucher_type == voucher_type, Voucher.fy == fy).scalar() or 0
    seq = last + 1
    short_fy = fy[2:]            # "2026-27" -> "26-27"
    return fy, seq, "%s/%s/%04d" % (VOUCHER_TYPES[voucher_type], short_fy, seq)


def _clean_lines(voucher_date, lines):
    # Post aur Alter dono ke liye ek hi jaanch: date, kam se kam 2 lines, Dr/Cr, ledger active, amount > 0, Dr = Cr (paise me)
    if not isinstance(voucher_date, date):
        raise VoucherError("Enter a valid voucher date.")
    if len(lines) < 2:
        raise VoucherError("A voucher needs at least two lines.")
    total_dr = total_cr = 0
    clean = []
    for ledger, side, amount in lines:
        if side not in ("Dr", "Cr"):
            raise VoucherError("Each line must be Dr or Cr.")
        if ledger is None or not ledger.is_active:
            raise VoucherError("A ledger in this voucher is missing or inactive.")
        cents = paise(amount)
        if cents <= 0:
            raise VoucherError("Amounts must be more than zero.")
        if side == "Dr":
            total_dr += cents
        else:
            total_cr += cents
        clean.append((ledger, side, cents))
    if total_dr != total_cr:
        raise VoucherError("Debit (%.2f) and credit (%.2f) are not equal." % (total_dr / 100, total_cr / 100))
    return clean


def log_voucher(voucher, action, by_id=None, note=None, before=None):
    # Edit log ki ek row (Created / Altered / Reversed). before = badlne se pehle ka snapshot (dict) — JSON me save.
    db.session.add(VoucherEditLog(voucher=voucher, action=action, by_id=by_id, note=(note or "")[:255] or None,
                                  before_json=json.dumps(before) if before is not None else None))


def post_voucher(voucher_type, voucher_date, lines, narration=None, source_type=None, source_id=None, created_by_id=None, reverses=None, reversal_reason=None):
    """lines = [(ledger, "Dr" ya "Cr", amount), ...]. Valid ho to Voucher + entries session me add karke Voucher lautata hai
    (commit caller karta hai, taaki document aur uska voucher ek saath save / rollback ho)."""
    if voucher_type not in VOUCHER_TYPES:
        raise VoucherError("Unknown voucher type.")
    clean = _clean_lines(voucher_date, lines)
    fy, seq, number = next_voucher_number(voucher_type, voucher_date)
    voucher = Voucher(voucher_no=number, fy=fy, seq=seq, voucher_type=voucher_type, voucher_date=voucher_date,
                      narration=(narration or "")[:255] or None, source_type=source_type, source_id=source_id, status="Posted",
                      reverses_voucher_id=reverses.id if reverses is not None else None, reversal_reason=reversal_reason,
                      created_by_id=created_by_id)
    db.session.add(voucher)
    for ledger, side, cents in clean:
        voucher.entries.append(VoucherEntry(ledger=ledger, side=side, amount=cents / 100))
    log_voucher(voucher, "Created", by_id=created_by_id, note="Reversal voucher" if reverses is not None else None)
    db.session.flush()
    return voucher


def snapshot(voucher):
    # Voucher ki ab ki halat (date, narration, entries) — edit log me "pehle kya tha" dikhane ke liye
    return {"date": voucher.voucher_date.isoformat(), "narration": voucher.narration,
            "entries": [{"ledger_id": e.ledger_id, "ledger": e.ledger.name, "side": e.side, "amount": e.amount} for e in voucher.entries]}


def alter_voucher(voucher, voucher_date, lines, narration=None, by_id=None):
    """Tally ka Alter: voucher ki date / lines / narration badalna. Number wahi rehta hai. Purani halat edit log me JSON snapshot ban ke bachti hai.
    Sirf Posted aur asli (reversal nahi) voucher; date usi financial year me rehni chahiye (warna number galat ho jayega).
    Returns purani entries ka list [(ledger, side, amount)] — caller party balance (current_balance) sync ke liye use karta hai. Commit caller karta hai."""
    if voucher.status != "Posted":
        raise VoucherError("A reversed voucher cannot be altered.")
    if voucher.reverses_voucher_id is not None:
        raise VoucherError("A reversal voucher cannot be altered.")
    clean = _clean_lines(voucher_date, lines)
    if fy_label(voucher_date) != voucher.fy:
        raise VoucherError("The date must stay inside financial year %s. Create a new voucher for another year." % voucher.fy)
    before = snapshot(voucher)
    old_lines = [(e.ledger, e.side, e.amount) for e in voucher.entries]
    new_total = sum(c for _l, s, c in clean if s == "Dr") / 100
    changes = []
    if voucher_date != voucher.voucher_date:
        changes.append("date %s to %s" % (voucher.voucher_date.isoformat(), voucher_date.isoformat()))
    if abs(new_total - voucher.total_amount) > 0.004:
        changes.append("amount %.2f to %.2f" % (voucher.total_amount, new_total))
    if (narration or None) != (voucher.narration or None):
        changes.append("narration")
    if not changes:
        changes.append("lines or ledgers")
    session = db.session
    session.info[ALTER_FLAG] = True
    try:
        for entry in list(voucher.entries):
            session.delete(entry)
        session.flush()
        session.expire(voucher, ["entries"])
        for ledger, side, cents in clean:
            voucher.entries.append(VoucherEntry(ledger=ledger, side=side, amount=cents / 100))
        voucher.voucher_date = voucher_date
        voucher.narration = (narration or "")[:255] or None
        if voucher.verified_at is not None:                 # 8.3: badli hui entry ko purana "verified" nishaan nahi — dobara check hogi
            voucher.verified_at = voucher.verified_by_id = None
            changes.append("verification removed")
        log_voucher(voucher, "Altered", by_id=by_id, note="Changed: " + ", ".join(changes), before=before)
        session.flush()
    finally:
        session.info.pop(ALTER_FLAG, None)
    return old_lines


def reverse_voucher(voucher, reason, voucher_date=None, created_by_id=None):
    """Ulta voucher (Dr <-> Cr). Asli voucher status 'Reversed' ho jaata hai, dono dikhte rehte hain. Dobara ya reversal ko reverse nahi."""
    if voucher.status != "Posted":
        raise VoucherError("This voucher is already reversed.")
    if voucher.reverses_voucher_id is not None:
        raise VoucherError("A reversal voucher cannot be reversed.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise VoucherError("Write the reason for reversing.")
    lines = [(e.ledger, "Cr" if e.side == "Dr" else "Dr", e.amount) for e in voucher.entries]
    reversal = post_voucher(voucher.voucher_type, voucher_date or date.today(), lines, narration="Reversal of %s: %s" % (voucher.voucher_no, reason),
                            source_type=voucher.source_type, source_id=voucher.source_id, created_by_id=created_by_id,
                            reverses=voucher, reversal_reason=reason)
    voucher.status = "Reversed"
    log_voucher(voucher, "Reversed", by_id=created_by_id, note="Reversed by %s: %s" % (reversal.voucher_no, reason))
    return reversal


def delete_voucher(voucher, by_id=None):
    """Tally ka Delete: voucher har list aur hisaab se hat jaata hai. Hard delete nahi: voucher row (aur uska number) rehti hai status 'Deleted' ke saath,
    aur uski lines edit log me JSON snapshot ban ke bachti hain. Cancel kiya hua voucher delete karne par uska ulta (reversal) voucher bhi saath jaata hai,
    warna hisaab ek taraf se bigad jaata. Commit caller karta hai."""
    if voucher.status == "Deleted":
        raise VoucherError("This voucher is already deleted.")
    session = db.session
    root = voucher if voucher.reverses_voucher_id is None else session.get(Voucher, voucher.reverses_voucher_id)
    targets = [root] + Voucher.query.filter(Voucher.reverses_voucher_id == root.id, Voucher.status != "Deleted").all()
    session.info[ALTER_FLAG] = True
    try:
        for target in targets:
            before = snapshot(target)
            before["bill_refs"] = [{"ledger_id": r.ledger_id, "sales_invoice_id": r.sales_invoice_id, "purchase_invoice_id": r.purchase_invoice_id,
                                    "type": r.ref_type, "name": r.ref_name, "amount": float(r.amount)} for r in target.bill_refs]
            log_voucher(target, "Deleted", by_id=by_id, note="Deleted %s" % target.voucher_no, before=before)
            for row in list(target.bill_refs) + list(target.entries):
                session.delete(row)                       # bill-wise hatne se invoice / bill phir se "baaki" ho jaata hai
            target.status = "Deleted"
        session.flush()
        for target in targets:
            session.expire(target, ["entries", "bill_refs"])
    finally:
        session.info.pop(ALTER_FLAG, None)


def ledger_balance(ledger):
    """Ledger ka balance sirf vouchers se, project ke sign rule me (Cr = plus, Dr = minus).
    Opening balance ab apna Opening voucher hai (opening.py), isliye Ledger.opening_balance field yahan alag se NAHI jodte (double count hoga)."""
    total = 0
    for entry in VoucherEntry.query.filter_by(ledger_id=ledger.id).all():
        total += paise(entry.amount) if entry.side == "Cr" else -paise(entry.amount)
    return total / 100
