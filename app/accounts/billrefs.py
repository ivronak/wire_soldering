# Accounts T1c: Tally ka bill-wise details — Receipt voucher (customer ka Cr) aur Payment voucher (vendor ka Dr) ka paisa invoice / bill ke saamne.
# Table voucher_bill_refs. Jo amount refs me nahi gaya wo "On account" (advance) hai — alag se store nahi, voucher entry se nikaalte hain.
# Sirf Posted (Reversed nahi) voucher ke refs gine jaate hain; invoice.paid / bill.paid (models.py) aur advance (collect.py) yahin ke hisaab se badhte hain.
from datetime import date

from sqlalchemy import func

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
        # Sirf bill par laga paisa ghatta hai; "Advance" / "New Ref" abhi kisi bill par nahi laga, wo advance hi hai
        refs = sum(paise(r.amount) for r in entry.voucher.bill_refs if r.ledger_id == party.ledger_id and (r.sales_invoice_id or r.purchase_invoice_id))
        total += max(paise(entry.amount) - refs, 0)
    return round(total / 100, 2)


def _name_taken(ledger_id, name, voucher):
    # Ek party ke do New Ref / Advance ka naam same nahi (Tally bhi nahi deta)
    return (VoucherBillRef.query.join(Voucher, Voucher.id == VoucherBillRef.voucher_id)
            .filter(VoucherBillRef.ledger_id == ledger_id, func.lower(VoucherBillRef.ref_name) == name.lower(),
                    Voucher.status == "Posted", VoucherBillRef.voucher_id != voucher.id).first() is not None)


def save_refs(voucher, refs):
    """refs = [{"ledger": id, "type": "Agst Ref", "doc": invoice_or_bill_id, "amount": float},
               {"ledger": id, "type": "New Ref" ya "Advance", "name": text, "due": "yyyy-mm-dd" ya "", "amount": float}]
    "On Account" store nahi hota (voucher amount me se refs ghata kar jo bacha). Voucher ke purane refs hata kar naye likhta hai.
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
            ref_type = row.get("type") or "Agst Ref"
            ledger_id, cents = int(row.get("ledger")), paise(float(row.get("amount")))
            doc_id = int(row.get("doc")) if ref_type == "Agst Ref" else None
            due = date.fromisoformat(row["due"]) if ref_type == "New Ref" and row.get("due") else None
        except (TypeError, ValueError, AttributeError):
            raise VoucherError("The bill-wise details could not be read.")
        if ref_type not in ("Agst Ref", "New Ref", "Advance", "On Account"):
            raise VoucherError("Unknown type of reference: %s" % ref_type)
        if cents < 0:
            raise VoucherError("A bill amount cannot be negative.")
        if cents == 0 or ref_type == "On Account":
            continue
        group = per_ledger.setdefault(ledger_id, {"docs": {}, "named": []})
        if ref_type == "Agst Ref":
            group["docs"][doc_id] = group["docs"].get(doc_id, 0) + cents
            continue
        name = " ".join(str(row.get("name") or "").split())[:40]
        if not name:
            raise VoucherError("Write a name for the %s." % ref_type)
        if any(other.lower() == name.lower() for _type, other, _due, _cents in group["named"]):
            raise VoucherError('The reference name "%s" is used twice.' % name)
        group["named"].append((ref_type, name, due, cents))
    for ledger_id, group in per_ledger.items():
        docs, named = group["docs"], group["named"]
        entries = [e for e in voucher.entries if e.ledger_id == ledger_id]
        ledger = entries[0].ledger if entries else None
        found = party_of(ledger) if ledger is not None else None
        if found is None or not eligible_kind(voucher.voucher_type, entries[0].side, found[0]):
            raise VoucherError("Bill-wise details are only for a customer in a Receipt or a vendor in a Payment.")
        kind, party = found
        entry_cents = sum(paise(e.amount) for e in entries)
        used = sum(docs.values()) + sum(cents for _type, _name, _due, cents in named)
        if used > entry_cents:
            raise VoucherError("The bill amounts for %s (%.2f) are more than the voucher amount (%.2f)." % (ledger.name, used / 100, entry_cents / 100))
        for ref_type, name, due, cents in named:
            if _name_taken(ledger_id, name, voucher):
                raise VoucherError('%s already has a reference named "%s".' % (ledger.name, name))
            db.session.add(VoucherBillRef(voucher_id=voucher.id, ledger_id=ledger_id, amount=cents / 100, ref_type=ref_type, ref_name=name, due_date=due))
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
    # Alter screen ke liye
    return [{"ledger": r.ledger_id, "type": r.ref_type, "doc": r.sales_invoice_id or r.purchase_invoice_id, "name": r.ref_name or "",
             "due": r.due_date.isoformat() if r.due_date else "", "amount": "%.2f" % r.amount} for r in voucher.bill_refs]
