# Accounts T1c: Tally ka bill-wise details — Receipt voucher (customer ka Cr) aur Payment voucher (vendor ka Dr) ka paisa invoice / bill ke saamne.
# Table voucher_bill_refs. Jo amount refs me nahi gaya wo "On account" (advance) hai — alag se store nahi, voucher entry se nikaalte hain.
# Sirf Posted (Reversed nahi) voucher ke refs gine jaate hain; invoice.paid / bill.paid (models.py) aur advance (collect.py) yahin ke hisaab se badhte hain.
from app.accounts.posting import VoucherError, paise
from app.extensions import db
from app.models import Customer, Vendor, Voucher, VoucherBillRef, VoucherEntry, PurchaseInvoice, SalesInvoice

TOL = 0.005


def party_of(ledger):
    """Ledger kis party ka hai: ('customer', Customer) / ('vendor', Vendor) / None."""
    customer = Customer.query.filter_by(ledger_id=ledger.id, is_deleted=False).first()
    if customer is not None:
        return "customer", customer
    vendor = Vendor.query.filter_by(ledger_id=ledger.id, is_deleted=False).first()
    if vendor is not None:
        return "vendor", vendor
    return None


def eligible_kind(voucher_type, side, kind):
    # Receipt me customer ka Cr, Payment me vendor ka Dr — bas yahi bill-wise hote hain
    return (voucher_type == "Receipt" and side == "Cr" and kind == "customer") or (voucher_type == "Payment" and side == "Dr" and kind == "vendor")


def party_kind_of_ledger_id():
    # Voucher screen ke liye: ledger id -> "customer" / "vendor" / None (ek saath sab, query kam)
    out = {}
    for lid, in db.session.query(Customer.ledger_id).filter(Customer.ledger_id.isnot(None), Customer.is_deleted == False).all():      # noqa: E712
        out[lid] = "customer"
    for lid, in db.session.query(Vendor.ledger_id).filter(Vendor.ledger_id.isnot(None), Vendor.is_deleted == False).all():           # noqa: E712
        out.setdefault(lid, "vendor")
    return out


def _own(invoice, voucher):
    # Is voucher ke apne refs jo is invoice par hain (alter ke waqt wapas "baaki" me jodne ke liye)
    if voucher is None or voucher.id is None:
        return 0.0
    return round(sum(float(r.amount) for r in invoice.bill_refs if r.voucher_id == voucher.id and r.voucher.status == "Posted"), 2)


def pending(invoice, voucher=None):
    # Invoice / bill ka baaki, is voucher ke apne refs ko hatakar (taaki alter me wahi amount dobara chun sakein)
    if invoice.status != "Posted" or invoice.is_deleted:
        return 0.0
    return round(max(invoice.total_amount - (invoice.paid - _own(invoice, voucher)) - invoice.credited, 0), 2)


def open_items(ledger, voucher=None):
    """Party ledger ke baaki bills (purana pehle): [{id, no, date, due, pending}]. kind ke hisaab se invoice ya purchase bill."""
    found = party_of(ledger)
    if found is None:
        return []
    kind, party = found
    out = []
    if kind == "customer":
        from app.models import Quotation
        rows = (SalesInvoice.query.join(Quotation, Quotation.id == SalesInvoice.quotation_id)
                .filter(Quotation.customer_id == party.id, SalesInvoice.status == "Posted", SalesInvoice.is_deleted == False)      # noqa: E712
                .order_by(SalesInvoice.invoice_date, SalesInvoice.id).all())
        for inv in rows:
            amount = pending(inv, voucher)
            if amount > TOL:
                out.append({"id": inv.id, "no": inv.invoice_no, "date": inv.invoice_date.isoformat(), "due": inv.due_on.isoformat(), "pending": amount})
    else:
        rows = (PurchaseInvoice.query.filter_by(vendor_id=party.id, status="Posted", is_deleted=False)
                .order_by(PurchaseInvoice.invoice_date, PurchaseInvoice.id).all())
        for bill in rows:
            amount = pending(bill, voucher)
            if amount > TOL:
                out.append({"id": bill.id, "no": bill.pi_no, "date": bill.invoice_date.isoformat(), "due": bill.due_on.isoformat(), "pending": amount, "ref": bill.vendor_invoice_no})
    return out


def advance_total(kind, party):
    """Party ka On-account (advance): Posted manual Receipt / Payment voucher ke party-entry me se refs hatakar jo bacha. Rupee me."""
    if party.ledger_id is None:
        return 0.0
    vtype, side = ("Receipt", "Cr") if kind == "customer" else ("Payment", "Dr")
    total = 0
    q = (db.session.query(VoucherEntry).join(Voucher, Voucher.id == VoucherEntry.voucher_id)
         .filter(VoucherEntry.ledger_id == party.ledger_id, VoucherEntry.side == side, Voucher.voucher_type == vtype,
                 Voucher.source_type == "manual", Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None)))
    for entry in q.all():
        refs = sum(paise(r.amount) for r in entry.voucher.bill_refs if r.ledger_id == party.ledger_id)
        total += max(paise(entry.amount) - refs, 0)
    return round(total / 100, 2)


def save_refs(voucher, refs):
    """refs = [{"ledger": id, "doc": invoice_or_bill_id, "amount": float}]. Voucher ke purane refs hata kar naye likhta hai.
    Galti par VoucherError. Commit caller karta hai. Voucher me party-entry na ho / eligible na ho to error (galat jagah refs nahi)."""
    for old in list(voucher.bill_refs):
        db.session.delete(old)
    db.session.flush()
    db.session.expire(voucher, ["bill_refs"])
    if not refs:
        return
    per_ledger = {}
    for row in refs:
        try:
            ledger_id, doc_id, cents = int(row.get("ledger")), int(row.get("doc")), paise(float(row.get("amount")))
        except (TypeError, ValueError):
            raise VoucherError("The bill-wise details could not be read.")
        if cents < 0:
            raise VoucherError("A bill amount cannot be negative.")
        if cents == 0:
            continue
        per_ledger.setdefault(ledger_id, {})
        per_ledger[ledger_id][doc_id] = per_ledger[ledger_id].get(doc_id, 0) + cents
    for ledger_id, docs in per_ledger.items():
        entries = [e for e in voucher.entries if e.ledger_id == ledger_id]
        ledger = entries[0].ledger if entries else None
        found = party_of(ledger) if ledger is not None else None
        if found is None or not eligible_kind(voucher.voucher_type, entries[0].side, found[0]):
            raise VoucherError("Bill-wise details are only for a customer in a Receipt or a vendor in a Payment.")
        kind, party = found
        entry_cents = sum(paise(e.amount) for e in entries)
        if sum(docs.values()) > entry_cents:
            raise VoucherError("The bill amounts for %s (%.2f) are more than the voucher amount (%.2f)." % (ledger.name, sum(docs.values()) / 100, entry_cents / 100))
        for doc_id, cents in docs.items():
            if kind == "customer":
                invoice = db.session.get(SalesInvoice, doc_id)
                owner_ok = invoice is not None and invoice.quotation.customer_id == party.id
                label = invoice.invoice_no if invoice is not None else "?"
            else:
                invoice = db.session.get(PurchaseInvoice, doc_id)
                owner_ok = invoice is not None and invoice.vendor_id == party.id
                label = invoice.pi_no if invoice is not None else "?"
            if not owner_ok:
                raise VoucherError("A bill does not belong to %s." % ledger.name)
            room = pending(invoice, voucher)
            if cents / 100 > room + TOL:
                raise VoucherError("%s: only %.2f is pending, but %.2f was entered." % (label, room, cents / 100))
            db.session.add(VoucherBillRef(voucher_id=voucher.id, ledger_id=ledger_id, amount=cents / 100,
                                          sales_invoice_id=invoice.id if kind == "customer" else None,
                                          purchase_invoice_id=invoice.id if kind == "vendor" else None))
    db.session.flush()
    db.session.expire(voucher, ["bill_refs"])


def refs_for_form(voucher):
    # Alter screen ke liye: [{ledger, doc, amount}]
    return [{"ledger": r.ledger_id, "doc": r.sales_invoice_id or r.purchase_invoice_id, "amount": "%.2f" % r.amount} for r in voucher.bill_refs]
