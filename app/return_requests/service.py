# Return request ka logic. Store request banata / cancel karta hai (app/return_requests/routes.py),
# accountant Tally me us par Credit / Debit note banata ya reject karta hai (app/tally/returns.py).
# Yahan stock ya paisa kabhi nahi badalta — wo kaam purane sales_returns / purchase_returns code ka hai, jab note banta hai.
from datetime import datetime

from app.auth import service as auth_service
from app.extensions import db
from app.inventory.money import q4
from app.models import PurchaseInvoice, ReturnRequest, ReturnRequestLine, SalesInvoice
from app.sales_returns.returns import returnable_invoices, returnable_qty

TOLERANCE = 0.00005
KINDS = ("sales", "purchase")


class RequestError(Exception):
    pass


def all_requests():
    return ReturnRequest.query.filter_by(is_deleted=False).order_by(ReturnRequest.id.desc()).all()


def pending_requests(kind=None):
    # Jinka note abhi banna baaki hai (note banakar cancel kiya ho to wo bhi wapas yahan)
    return [r for r in all_requests() if r.state == "Pending" and (kind is None or r.kind == kind)]


def _asked(kind):
    """Pending requests me pehle se maangi hui qty: {line_id: [qty, rejected_qty]} — taaki ek hi maal do baar na maanga jaye."""
    asked = {}
    for request in pending_requests(kind):
        for line in request.lines:
            key = line.sales_invoice_line_id if kind == "sales" else line.purchase_invoice_line_id
            row = asked.setdefault(key, [0.0, 0.0])
            row[0] += line.qty
            row[1] += line.rejected_qty
    return asked


def bill_choices(kind):
    """Store ke form ke liye: jin invoice / bill me abhi kuch wapas maanga ja sakta hai. Rate / paisa yahan nahi bhejte (Store ko sirf qty)."""
    asked = _asked(kind)
    out = []
    if kind == "sales":
        for invoice in returnable_invoices():
            lines = []
            for line in invoice.lines:
                left = q4(returnable_qty(line) - asked.get(line.id, [0, 0])[0])
                if left <= TOLERANCE:
                    continue
                lines.append({"id": line.id, "item": line.product.name, "unit": line.product.base_unit.code if line.product.base_unit else "", "left": left})
            if lines:
                out.append({"id": invoice.id, "no": invoice.invoice_no, "party": invoice.quotation.customer.name,
                            "date": invoice.invoice_date.isoformat(), "lines": lines})
        return out
    for bill in PurchaseInvoice.query.filter_by(status="Posted", is_deleted=False).order_by(PurchaseInvoice.id.desc()).all():
        lines = []
        for line in bill.lines:
            taken = asked.get(line.id, [0, 0])
            passed = max(q4(line.returnable_passed - taken[0]), 0.0)
            rejected = max(q4(line.returnable_rejected - taken[1]), 0.0)
            if passed <= TOLERANCE and rejected <= TOLERANCE:
                continue
            info = line.return_info
            lines.append({"id": line.id, "item": info["material"], "unit": info["unit"], "lot": info["lot"], "left": passed, "left_rejected": rejected})
        if lines:
            out.append({"id": bill.id, "no": bill.pi_no, "party": bill.vendor.name, "date": bill.invoice_date.isoformat(), "lines": lines})
    return out


def _next_no(on_date):
    prefix = "RR-%d-" % on_date.year
    last = 0
    for (number,) in db.session.query(ReturnRequest.request_no).filter(ReturnRequest.request_no.like(prefix + "%")).all():
        try:
            last = max(last, int(number.split("-")[-1]))
        except ValueError:
            pass
    return "%s%03d" % (prefix, last + 1)


def create_request(kind, bill_id, request_date, reason, wanted):
    """wanted = {line_id: (qty, extra)} — sales me extra = damaged, purchase me extra = rejected maal me se qty.
    Galti par RequestError. Commit caller karta hai."""
    if kind not in KINDS:
        raise RequestError("Choose customer return or return to vendor.")
    choice = next((b for b in bill_choices(kind) if b["id"] == bill_id), None)
    if choice is None:
        raise RequestError("Choose a bill that still has goods to return.")
    model = SalesInvoice if kind == "sales" else PurchaseInvoice
    bill = db.session.get(model, bill_id)
    if request_date < bill.invoice_date:
        raise RequestError("The return date cannot be before the bill date.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise RequestError("Write the reason for the return.")

    picked = []
    for line in choice["lines"]:
        qty, extra = wanted.get(line["id"], (0.0, 0.0))
        qty, extra = q4(qty), q4(extra)
        if qty < 0 or extra < 0:
            raise RequestError("%s: quantities cannot be negative." % line["item"])
        if kind == "sales":
            if qty <= TOLERANCE:
                if extra > TOLERANCE:
                    raise RequestError("%s: enter the returned quantity too." % line["item"])
                continue
            if qty > line["left"] + TOLERANCE:
                raise RequestError("%s: only %g can be returned." % (line["item"], line["left"]))
            if extra > qty + TOLERANCE:
                raise RequestError("%s: damaged quantity cannot be more than the returned quantity." % line["item"])
            picked.append({"sales_invoice_line_id": line["id"], "qty": qty, "damaged_qty": extra})
        else:
            if qty <= TOLERANCE and extra <= TOLERANCE:
                continue
            if qty > line["left"] + TOLERANCE:
                raise RequestError("%s: only %g of the passed goods can be returned." % (line["item"], line["left"]))
            if extra > line["left_rejected"] + TOLERANCE:
                raise RequestError("%s: only %g of the rejected goods can be returned." % (line["item"], line["left_rejected"]))
            picked.append({"purchase_invoice_line_id": line["id"], "qty": qty, "rejected_qty": extra})
    if not picked:
        raise RequestError("Enter the quantity for at least one item.")

    request = ReturnRequest(request_no=_next_no(request_date), kind=kind, request_date=request_date, reason=reason[:255], status="Pending",
                            created_by_id=auth_service.actor_id(), **{("sales_invoice_id" if kind == "sales" else "purchase_invoice_id"): bill_id})
    db.session.add(request)
    db.session.flush()
    for row in picked:
        db.session.add(ReturnRequestLine(request_id=request.id, **row))
    db.session.flush()
    return request


def open_request(request_id, kind, bill_id):
    # Accountant note banate waqt: request abhi Pending ho aur usi bill ki ho
    request = db.session.get(ReturnRequest, request_id)
    if request is None or request.is_deleted or request.kind != kind:
        raise RequestError("This return request was not found.")
    if request.state != "Pending":
        raise RequestError("%s is already %s." % (request.request_no, request.state.lower()))
    if (request.sales_invoice_id if kind == "sales" else request.purchase_invoice_id) != bill_id:
        raise RequestError("%s is for bill %s." % (request.request_no, request.bill_no))
    return request


def mark_done(request, note):
    request.status = "Done"
    if request.kind == "sales":
        request.sales_return_id = note.id
    else:
        request.purchase_return_id = note.id
    request.closed_note = None
    request.closed_at = datetime.utcnow()
    request.closed_by_id = auth_service.actor_id()
    db.session.flush()


def close_for_cancelled_bill(kind, bill_id):
    """Asli invoice / bill cancel hua to us par ruki requests ka koi matlab nahi — Cancelled kar do (wajah ke saath).
    Bill cancel karne wala code ise bulata hai (sales_invoices/billing.py, purchase_invoices/posting.py)."""
    for request in pending_requests(kind):
        if (request.sales_invoice_id if kind == "sales" else request.purchase_invoice_id) == bill_id:
            close_request(request, "Cancelled", "The original bill was cancelled.")


def problem(request):
    """Pending request ab maangi hui qty tak poori nahi ho sakti (accountant ne bina request ke note bana diya) to wajah, warna None.
    Ise apne aap band nahi karte: wo note cancel ho jaye to request phir sahi ho jaati hai."""
    bill = request.sales_invoice if request.kind == "sales" else request.purchase_invoice
    if bill.status == "Cancelled":
        return "The original bill was cancelled."
    for line in request.lines:
        if request.kind == "sales":
            left = max(returnable_qty(line.sales_invoice_line), 0)
            if line.qty > left + TOLERANCE:
                return "%s: only %g is left to return on this bill." % (line.item_name, left)
        else:
            bill_line = line.purchase_invoice_line
            if line.qty > bill_line.returnable_passed + TOLERANCE or line.rejected_qty > bill_line.returnable_rejected + TOLERANCE:
                return "%s: only %g good and %g rejected are left to return on this bill." % (line.item_name, bill_line.returnable_passed, bill_line.returnable_rejected)
    return None


def close_request(request, status, note):
    """status = "Rejected" (accountant) ya "Cancelled" (store). Wajah zaroori. Request delete kabhi nahi hoti."""
    if request.state != "Pending":
        raise RequestError("%s is already %s." % (request.request_no, request.state.lower()))
    note = (note or "").strip()
    if len(note) < 3:
        raise RequestError("Write the reason.")
    request.status = status
    request.closed_note = note[:255]
    request.closed_at = datetime.utcnow()
    request.closed_by_id = auth_service.actor_id()
    db.session.flush()
