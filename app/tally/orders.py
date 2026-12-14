# 5.8: Purchase Order aur Quotation Tally view me, SIRF DEKHNE ke liye (client: ye Tally se nahi banenge, accountant bas dekhe).
# Banana / badalna ERP ke Purchase Orders aur Quotations page se hi hota hai. Hisaab wahi model ka `summary` deta hai (print wala total),
# isliye yahan alag se GST nahi jodte. Ye routes tally_bp par judte hain (app/__init__.py me import).
from flask import abort, render_template

from app.accounts.tally_reports import inr
from app.dispatch.stock import dispatch_state, dispatched_qty
from app.extensions import db
from app.models import PurchaseOrder, Quotation
from app.tally.reports import _ctx, _period
from app.tally.routes import tally_bp

# Cancel / reject hue order Grand Total me nahi judte (wo asli order nahi rahe)
PO_DEAD = ("Cancelled",)
QUOTE_DEAD = ("Cancelled", "Rejected")


def _money(value):
    """Rupaye (float) -> '1,23,456.78'."""
    return inr(int(round((value or 0) * 100)))


def _po_status(po):
    # ERP ki list jaisa naam: Cancelled PO = "Short closed"
    return "Short closed" if po.status == "Cancelled" else po.status


def _quote_status(quotation):
    # Ordered quotation ke saath dispatch ka haal bhi (Not / Partly / Dispatched)
    state = dispatch_state(quotation)
    return "%s - %s" % (quotation.status, state) if state else quotation.status


def _quote_no(quotation):
    return "%s R%d" % (quotation.quote_no, quotation.revision_no) if quotation.revision_no else quotation.quote_no


def _register(title, orders, endpoint, date_from, date_to, today, party_head, empty):
    # orders = [{date, party, number, status, total, dead, id}]
    return render_template("tally_r_orders.html", orders=orders, endpoint=endpoint, money=_money, party_head=party_head, empty=empty,
                           total=sum(o["total"] for o in orders if not o["dead"]), any_dead=any(o["dead"] for o in orders),
                           **_ctx(title, date_from, date_to, today))


@tally_bp.route("/tally/r/purchase-orders")
def r_purchase_orders():
    today, date_from, date_to = _period()
    found = (PurchaseOrder.query.filter(PurchaseOrder.is_deleted == False, PurchaseOrder.po_date >= date_from, PurchaseOrder.po_date <= date_to)
             .order_by(PurchaseOrder.po_date, PurchaseOrder.id).all())
    orders = [{"id": po.id, "date": po.po_date, "party": po.vendor.name, "number": po.po_no, "status": _po_status(po),
               "total": po.summary["grand_total"], "dead": po.status in PO_DEAD} for po in found]
    return _register("Purchase Order Register", orders, "tally.r_purchase_order", date_from, date_to, today, "Supplier",
                     "No purchase orders in this period.")


@tally_bp.route("/tally/r/quotations")
def r_quotations():
    today, date_from, date_to = _period()
    found = (Quotation.query.filter(Quotation.is_deleted == False, Quotation.quote_date >= date_from, Quotation.quote_date <= date_to)
             .order_by(Quotation.quote_date, Quotation.id).all())
    orders = [{"id": q.id, "date": q.quote_date, "party": q.customer.name, "number": _quote_no(q), "status": _quote_status(q),
               "total": q.summary["grand_total"], "dead": q.status in QUOTE_DEAD} for q in found]
    return _register("Quotation (Sales Order) Register", orders, "tally.r_quotation", date_from, date_to, today, "Customer",
                     "No quotations in this period.")


def _view(title, number, when, **extra):
    # Ek order ka Tally jaisa screen; period me sirf us order ki tareekh
    today, _from, _to = _period()
    return render_template("tally_r_order_view.html", number=number, when=when, money=_money, **_ctx(title, when, when, today, single=True, **extra))


@tally_bp.route("/tally/r/purchase-orders/<int:order_id>")
def r_purchase_order(order_id):
    po = db.session.get(PurchaseOrder, order_id)
    if po is None or po.is_deleted:
        abort(404)
    lines = []
    for line in sorted(po.lines, key=lambda row: row.id):
        material = line.raw_material
        lines.append({"item": material.name if material else "Item", "code": material.code if material else "", "qty": line.ordered_qty,
                      "done": line.received_qty, "unit": line.unit.code if line.unit else "", "rate": line.rate, "discount": 0,
                      "amount": round((line.ordered_qty or 0) * (line.rate or 0), 2)})
    facts = [("Party A/c name", po.vendor.name), ("Godown", po.warehouse.name if po.warehouse else ""),
             ("Expected delivery", po.expected_delivery_date), ("Payment terms", po.payment_terms.name if po.payment_terms else ""),
             ("Supplier invoice no.", po.vendor_invoice_no), ("Status", _po_status(po)),
             ("Short closed because", po.short_close_reason), ("Narration", po.remarks)]
    return _view("Purchase Order", po.po_no, po.po_date, facts=facts, lines=lines, done_head="Received", show_discount=False,
                 s=po.summary, charges_taxed=bool(po.gst_on_charges), source="Purchase Orders")


@tally_bp.route("/tally/r/quotations/<int:order_id>")
def r_quotation(order_id):
    quotation = db.session.get(Quotation, order_id)
    if quotation is None or quotation.is_deleted:
        abort(404)
    ordered = quotation.status == "Ordered"
    lines = []
    for line in quotation.lines:
        product = line.product
        lines.append({"item": product.name, "code": product.code, "qty": line.qty, "done": dispatched_qty(line) if ordered else None,
                      "unit": product.base_unit.code if product.base_unit else "", "rate": line.rate, "discount": line.discount_percent or 0,
                      "amount": line.net_value})
    facts = [("Party A/c name", quotation.customer.name), ("Valid until", quotation.valid_until), ("Needed by", quotation.needed_by_date),
             ("Payment terms", quotation.payment_terms.name if quotation.payment_terms else ""), ("Delivery terms", quotation.delivery_terms),
             ("Customer PO no.", quotation.customer_po_no), ("Customer PO date", quotation.customer_po_date),
             ("Status", _quote_status(quotation)), ("Terms", quotation.terms), ("Internal note", quotation.notes)]
    return _view("Quotation (Sales Order)", _quote_no(quotation), quotation.quote_date, facts=facts, lines=lines,
                 done_head="Dispatched" if ordered else "", show_discount=any(line["discount"] for line in lines),
                 s=quotation.summary, charges_taxed=True, source="Quotations")
