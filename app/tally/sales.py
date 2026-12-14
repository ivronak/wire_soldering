# Accounts T6: Tally ka Sales Voucher (F8) aur Credit Note (Alt+F6) — Tally screen se, peeche wahi billing / returns ka hisaab.
# Tally me Sales voucher "Delivery Note" ke against bharta hai; yahan bhi: party -> order (quotation) -> delivery notes (challan) -> items -> Accept.
# Stock, cost, loss gate (rate cost se kam => Waiting approval), GST, voucher posting sab app/sales_invoices/billing.py aur app/sales_returns/returns.py ka purana
# code hai — yahan sirf screen aur JSON. Cancel / Owner approval bhi yahin se. Permission: Invoices / Sales returns ka Edit (guard_map OVERRIDES).
import json
from datetime import datetime

from flask import jsonify, render_template, request, url_for

from app.accounts import gst_rates
from app.accounts.gst_ledgers import preview_lines
from app.accounts.statement import dr_cr_text
from app.auth import service as auth_service
from app.extensions import db
from app.models import Charge, Customer, DeliveryChallan, Quotation, SalesInvoice, SalesReturn, SalesVoucherType
from app.production_orders.scheduler import today_ist
from app.return_requests import service as return_service
from app.sales_invoices.billing import BillingError, approve_loss, cancel_invoice, challan_totals, create_invoice, next_invoice_no, unbilled_challans
from app.sales_invoices.history import last_rates, sales_of
from app.sales_invoices.routes import drawer_data, todo_rows
from app.sales_returns.returns import ReturnError, cancel_return, create_return, returnable_invoices, returnable_qty, returned_qty
from app.tally.returns import prefill
from app.tally.routes import allowed, shell_config, tally_bp
from app.tax import calc_tax, line_value


def _json_error(message, status=400):
    return jsonify(success=False, error=message), status


def _body():
    # Screen se JSON ek hi form field "payload" me aata hai (CSRF ke saath form-encoded fetch)
    try:
        return json.loads(request.form.get("payload") or "{}")
    except ValueError:
        return {}


def _num(value, default=0.0):
    try:
        return float(str(value).strip()) if str(value).strip() != "" else default
    except ValueError:
        raise BillingError("Enter valid numbers.")


# ---------------- Sales voucher (F8) ----------------

def _party_data():
    """Party (customer) jinke challan ka bill abhi nahi bana: [{id, label, bal, quotations: [...]}] — drawer_data wahi purana, customer ke hisaab se jodkar."""
    rows = todo_rows()
    drawer = drawer_data(rows)
    # 5.9: har item ka pichhla bill rate. Margin % sirf Profit ke View wale ko (F7 jaisa hi niyam)
    sales = sales_of([line.product_id for row in rows for line in row["q"].lines])
    with_margin = allowed("tally.r_stock_profit")
    parties = {}
    for row, quote in zip(rows, drawer):
        customer = row["q"].customer
        product_of = {line.id: line.product_id for line in row["q"].lines}
        for line in quote["lines"]:
            line.pop("cost", None)      # ERP drawer ka data hai; is screen ko cost nahi chahiye, isliye browser tak nahi bhejte
            line["last"] = last_rates(sales.get(product_of[line["line_id"]], []), customer.id, with_margin)
        party = parties.setdefault(customer.id, {"id": customer.id, "label": customer.name, "quotations": [], "buyer": _buyer_details(customer),
                                                 "bal": dr_cr_text(-(customer.ledger.current_balance if customer.ledger else 0))})
        for item in quote["challans"]:                       # Dispatch Details popup challan se pehle se bhara aata hai
            challan = db.session.get(DeliveryChallan, item["id"])
            item.update(transporter=challan.transporter or "", vehicle=challan.vehicle_no or "", lr_no=challan.lr_no or "")
        party["quotations"].append(quote)
    return sorted(parties.values(), key=lambda p: p["label"].lower())


def _buyer_details(customer):
    # Party Details popup: Tally ledger me jo likha hai, warna customer master se
    ledger = customer.ledger
    state = customer.state.name if customer.state else ""
    return {"buyer": customer.name,
            "mailing_name": (ledger.mailing_name if ledger else None) or customer.name,
            "address": customer.address or "",
            "state": state,
            "country": (ledger.country if ledger else None) or "India",
            "reg_type": (ledger.gst_reg_type if ledger else None) or ("Regular" if customer.gstin else "Unregistered/Consumer"),
            "gstin": customer.gstin or "",
            "place_of_supply": (ledger.place_of_supply if ledger else None) or state}


DISPATCH_FIELDS = ("doc_no", "through", "destination", "carrier", "lr_no", "lr_date", "vehicle")


def _typed(source, key, limit):
    return " ".join(str(source.get(key) or "").split())[:limit]


def _read_details(body, quotation, challans):
    """Dono popup ka data. Party me sirf Mailing name aur Address badal sakte hain; GSTIN / State master se hi aate hain,
    kyunki unse CGST + SGST ya IGST tay hota hai."""
    typed = body.get("dispatch") if isinstance(body.get("dispatch"), dict) else {}
    dispatch = {key: _typed(typed, key, 100) for key in DISPATCH_FIELDS if _typed(typed, key, 100)}
    dispatch["delivery_notes"] = ", ".join(c.challan_no for c in challans)
    buyer = _buyer_details(quotation.customer)
    typed = body.get("buyer") if isinstance(body.get("buyer"), dict) else {}
    for key in ("mailing_name", "address"):
        if _typed(typed, key, 255):
            buyer[key] = _typed(typed, key, 255)
    return dispatch, buyer


def _active_types():
    return SalesVoucherType.query.filter_by(is_active=True).order_by(SalesVoucherType.id).all()


@tally_bp.route("/tally/sales/new")
def sales_new():
    # F8: ek se zyada Sales voucher type ho to pehle poocho (Tally ka F8 popup), ek hi ho to seedha voucher
    types = _active_types()
    sales_type = next((t for t in types if t.id == request.args.get("type", type=int)), None)
    if sales_type is None and len(types) == 1:
        sales_type = types[0]
    if sales_type is None and types:
        keep = {"q": request.args.get("q")} if request.args.get("q") else {}
        items = [(t.name, url_for("tally.sales_new", type=t.id, **keep)) for t in types]
        return render_template("tally_menu.html", title="Sales Voucher Type", items=items, back=url_for("tally.gateway"), config=shell_config())
    charges = [{"id": c.id, "label": c.name} for c in Charge.query.filter_by(is_deleted=False, is_active=True).order_by(Charge.name).all()]
    nxt = next_invoice_no(today_ist(), sales_type.prefix if sales_type else None)
    parties = _party_data()
    pre = None                                       # ?q=<quotation id>: Dispatch / Quotation page ke "Create invoice" se party + order pehle se chuna hua
    q_id = request.args.get("q", type=int)
    for party in parties:
        if q_id and any(q["id"] == q_id for q in party["quotations"]):
            pre = {"party": party["id"], "quote": q_id}
    data = {"parties": parties, "preselect": pre, "charges": charges, "today": today_ist().isoformat(), "next": nxt,
            "salesType": sales_type.id if sales_type else None,
            "urls": {"preview": url_for("tally.sales_preview"), "save": url_for("tally.sales_create")}}
    back = url_for("tally.gateway")
    return render_template("tally_sales.html", s=data, type_name=sales_type.name if sales_type else "Sales", many_types=len(types) > 1, config=shell_config(back=back))


def _read_sales(body):
    """(quotation, challans, rates, discounts, charges) — galat ho to BillingError."""
    quotation = db.session.get(Quotation, int(body.get("quotation") or 0))
    if quotation is None or quotation.is_deleted:
        raise BillingError("Choose the party and the order first.")
    chosen = {int(x) for x in body.get("challans", [])}
    challans = [c for c in unbilled_challans(quotation) if c.id in chosen]
    if not challans:
        raise BillingError("Choose at least one delivery note to bill.")
    rates, discounts = {}, {}
    for key, raw in (body.get("rates") or {}).items():
        if str(raw).strip() != "":
            rates[int(key)] = _num(raw)
    for key, raw in (body.get("discounts") or {}).items():
        if str(raw).strip() != "":
            discounts[int(key)] = _num(raw)
    charges = []
    for row in body.get("charges") or []:
        charge = db.session.get(Charge, int(row.get("charge") or 0))
        if charge is None or charge.is_deleted or not charge.is_active:
            raise BillingError("Choose a charge from the list.")
        amount = _num(row.get("amount"))
        if amount <= 0:
            raise BillingError("%s: enter an amount more than zero." % charge.name)
        if row.get("effect") not in ("add", "minus"):
            raise BillingError("%s: choose Add or Minus." % charge.name)
        charges.append({"charge_id": charge.id, "amount": round(amount, 2), "effect": row["effect"]})
    return quotation, challans, rates, discounts, charges


@tally_bp.route("/tally/sales/preview", methods=["POST"])
def sales_preview():
    # Bina save kiye total dikhata hai (wahi calc_tax jo invoice banate waqt chalta hai) + loss warning
    body = _body()
    try:
        quotation, challans, rates, discounts, charges = _read_sales(body)
        totals = challan_totals(challans)
        try:
            bill_day = datetime.strptime(str(body.get("date") or ""), "%Y-%m-%d").date()      # 3.6: GST bill ki tareekh se
        except ValueError:
            bill_day = today_ist()
        lines, tax_lines, loss = [], [], []
        for qline in quotation.lines:
            if qline not in totals:
                continue
            qty = round(totals[qline]["qty"], 4)
            rate = rates.get(qline.id, qline.rate)
            disc = discounts.get(qline.id, qline.discount_percent or 0)
            if rate < 0 or disc < 0 or disc > 100:
                raise BillingError("%s: check the rate and discount." % qline.product.name)
            net = round(line_value(qty, rate) - round(line_value(qty, rate) * disc / 100, 2), 2)
            gst = gst_rates.line_percent(qline, bill_day)
            lines.append({"line": qline.id, "qty": qty, "net": net, "gst": gst})
            tax_lines.append((net, gst))
            unit_net = round(rate * (1 - disc / 100), 4)
            if round(totals[qline]["cost"], 2) > round(unit_net, 2):
                loss.append(qline.product.name)
        net_charges = sum(-c["amount"] if c["effect"] == "minus" else c["amount"] for c in charges)
        result = calc_tax(tax_lines, round(net_charges, 2))
        gst_rows = preview_lines("output", quotation.is_inter_state, result["tax_total"], tax_lines, round(net_charges, 2))
        return jsonify(success=True, lines=lines, items_total=result["items_total"], charges_net=result["charges_net"], tax_total=result["tax_total"],
                       gst=gst_rows, inter=quotation.is_inter_state, grand_total=result["grand_total"], loss=loss)
    except BillingError as error:
        return _json_error(str(error))


@tally_bp.route("/tally/sales/new", methods=["POST"])
def sales_create():
    body = _body()
    try:
        quotation, challans, rates, discounts, charges = _read_sales(body)
        try:
            invoice_date = datetime.strptime(str(body.get("date") or ""), "%Y-%m-%d").date()
        except ValueError:
            raise BillingError("Enter a valid voucher date.")
        if invoice_date > today_ist():
            raise BillingError("The voucher date cannot be in the future.")
        sales_type = db.session.get(SalesVoucherType, int(body.get("sales_type") or 0))
        if body.get("sales_type") and (sales_type is None or not sales_type.is_active):
            raise BillingError("Choose an active sales voucher type.")
        invoice = create_invoice(quotation, challans, invoice_date, rates, discounts, remarks=(body.get("narration") or "").strip()[:255] or None, charges=charges,
                                 sales_type=sales_type)
        invoice.dispatch_details, invoice.party_details = _read_details(body, quotation, challans)
        db.session.commit()
    except BillingError as error:
        db.session.rollback()
        return _json_error(str(error))
    if invoice.status == "Waiting approval":
        return jsonify(success=True, message="Invoice %s is saved but NOT posted: the rate is below cost (loss %s). The Owner must approve it first." % (invoice.invoice_no, "{:,.2f}".format(invoice.loss_amount)),
                       redirect=url_for("tally.sales_waiting"))
    again = url_for("tally.sales_new", type=sales_type.id) if sales_type else url_for("tally.sales_new")      # Tally jaisa: agla bill usi type ka
    return jsonify(success=True, message="%s invoice %s saved. Total %s." % (sales_type.name if sales_type else "Sales", invoice.invoice_no, "{:,.2f}".format(invoice.total_amount)), redirect=again)


# ---------------- Sales voucher type ka master (Create / Alter) ----------------

def _type_form(sales_type=None):
    back = url_for("tally.pick_alter", kind="salestype") if sales_type else url_for("tally.create_menu")
    save = url_for("tally.sales_type_update", type_id=sales_type.id) if sales_type else url_for("tally.sales_type_create")
    return render_template("tally_sales_type.html", row=sales_type, back=back, save_url=save, config=shell_config(back=back))


def _save_type(sales_type):
    # Naam zaroori aur anokha; prefix (ho to) sirf A-Z / 0-9, 6 tak. Kam se kam ek type chalu rehna chahiye.
    name = " ".join((request.form.get("name") or "").split())[:50]
    prefix = (request.form.get("prefix") or "").strip().upper()
    active = (request.form.get("active") or "yes") == "yes"
    if not name:
        return _json_error("Name is required.")
    clash = SalesVoucherType.query.filter(db.func.lower(SalesVoucherType.name) == name.lower()).first()
    if clash is not None and clash is not sales_type:
        return _json_error('A sales voucher type named "%s" already exists.' % clash.name)
    if prefix and not (len(prefix) <= 6 and prefix.isascii() and prefix.isalnum()):
        return _json_error("The number prefix can only be up to 6 letters or digits.")
    created = sales_type is None
    if not created and not active and [t.id for t in _active_types()] == [sales_type.id]:
        return _json_error("At least one sales voucher type must stay active.")
    if created:
        sales_type = SalesVoucherType()
        db.session.add(sales_type)
    sales_type.name, sales_type.prefix, sales_type.is_active = name, prefix or None, active
    db.session.flush()
    auth_service.audit("sales_type.save", "sales_voucher_type", sales_type.id, {"name": name, "prefix": prefix, "active": active})
    db.session.commit()
    return jsonify(success=True, message='Sales voucher type "%s" %s.' % (name, "created" if created else "altered"),
                   redirect=url_for("tally.sales_type_new") if created else url_for("tally.pick_alter", kind="salestype"))


@tally_bp.route("/tally/sales-type/new")
def sales_type_new():
    return _type_form()


@tally_bp.route("/tally/sales-type/new", methods=["POST"])
def sales_type_create():
    return _save_type(None)


@tally_bp.route("/tally/sales-type/<int:type_id>/alter")
def sales_type_alter(type_id):
    return _type_form(db.get_or_404(SalesVoucherType, type_id))


@tally_bp.route("/tally/sales-type/<int:type_id>/alter", methods=["POST"])
def sales_type_update(type_id):
    return _save_type(db.get_or_404(SalesVoucherType, type_id))


# ---------------- Owner approval (rate cost se kam) ----------------

@tally_bp.route("/tally/sales/waiting")
def sales_waiting():
    rows = SalesInvoice.query.filter_by(status="Waiting approval", is_deleted=False).order_by(SalesInvoice.id).all()
    return render_template("tally_sales_waiting.html", rows=rows, config=shell_config(back=url_for("tally.gateway")),
                           approve_url=url_for("tally.sales_approve", invoice_id=0))


@tally_bp.route("/tally/sales/<int:invoice_id>/approve", methods=["POST"])
def sales_approve(invoice_id):
    invoice = SalesInvoice.query.filter_by(id=invoice_id, is_deleted=False).first_or_404()
    note = (request.form.get("note") or "").strip()[:255]
    if len(note) < 3:
        return _json_error("Write why this loss is accepted.")
    try:
        approve_loss(invoice, note)
        db.session.commit()
    except BillingError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Invoice %s approved and posted." % invoice.invoice_no, redirect=url_for("tally.sales_waiting"))


@tally_bp.route("/tally/sales/<int:invoice_id>/cancel", methods=["POST"])
def sales_cancel(invoice_id):
    invoice = SalesInvoice.query.filter_by(id=invoice_id, is_deleted=False).first_or_404()
    reason = (request.form.get("reason") or "").strip()[:255]
    if len(reason) < 3:
        return _json_error("Write why the invoice is cancelled.")
    try:
        cancel_invoice(invoice, reason)
        db.session.commit()
    except BillingError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Invoice %s cancelled. Its delivery notes can be billed again." % invoice.invoice_no, redirect=url_for("tally.r_daybook", type="Sales"))


# ---------------- Credit note (Alt+F6) ----------------

def _invoice_data():
    out = []
    for inv in returnable_invoices():
        lines = []
        for line in inv.lines:
            left = returnable_qty(line)
            if left <= 0.00005:
                continue
            lines.append({"id": line.id, "product": line.product.name, "unit": line.product.base_unit.code if line.product.base_unit else "", "qty": line.qty,
                          "returned": returned_qty(line), "left": left, "rate": line.rate, "disc": line.discount_percent or 0,
                          "gst": line.tax_rate.rate_percent if line.tax_rate else 0})
        out.append({"id": inv.id, "label": inv.invoice_no, "right": inv.quotation.customer.name, "date": inv.invoice_date.isoformat(), "lines": lines, "inter": inv.is_inter_state})
    return out


@tally_bp.route("/tally/creditnote/new")
def credit_new():
    data = {"invoices": _invoice_data(), "today": today_ist().isoformat(), "prefill": prefill("sales"),
            "urls": {"preview": url_for("tally.credit_preview"), "save": url_for("tally.credit_create")}}
    return render_template("tally_credit.html", c=data, config=shell_config(back=url_for("tally.gateway")))


def _read_credit(body):
    invoice = db.session.get(SalesInvoice, int(body.get("invoice") or 0))
    if invoice is None or invoice.is_deleted:
        raise ReturnError("Choose the invoice first.")
    wanted = {}
    for key, row in (body.get("lines") or {}).items():
        try:
            wanted[int(key)] = (float(row.get("qty") or 0), float(row.get("damaged") or 0))
        except ValueError:
            raise ReturnError("Enter valid quantities.")
    return invoice, wanted


@tally_bp.route("/tally/creditnote/preview", methods=["POST"])
def credit_preview():
    body = _body()
    try:
        invoice, wanted = _read_credit(body)
        tax_lines, gross = [], 0
        for line in invoice.lines:
            qty = wanted.get(line.id, (0, 0))[0]
            if qty <= 0:
                continue
            g = line_value(round(qty, 4), line.rate or 0)
            net = round(g - round(g * (line.discount_percent or 0) / 100, 2), 2)
            tax_lines.append((net, line.tax_rate.rate_percent if line.tax_rate else 0))
        result = calc_tax(tax_lines, 0)
        gst_rows = preview_lines("output", invoice.tax_type == "inter", result["tax_total"], tax_lines)
        return jsonify(success=True, items_total=result["items_total"], tax_total=result["tax_total"], gst=gst_rows, inter=invoice.tax_type == "inter",
                       grand_total=result["grand_total"])
    except ReturnError as error:
        return _json_error(str(error))


@tally_bp.route("/tally/creditnote/new", methods=["POST"])
def credit_create():
    body = _body()
    try:
        invoice, wanted = _read_credit(body)
        try:
            return_date = datetime.strptime(str(body.get("date") or ""), "%Y-%m-%d").date()
        except ValueError:
            raise ReturnError("Enter a valid voucher date.")
        if return_date > today_ist():
            raise ReturnError("The voucher date cannot be in the future.")
        outstanding_before = invoice.outstanding
        # Store ki request se bana rahe hain to pehle dekho wo abhi baaki hai aur isi invoice ki hai
        asked = return_service.open_request(int(body["request"]), "sales", invoice.id) if body.get("request") else None
        ret = create_return(invoice, return_date, body.get("reason"), wanted)
        if asked:
            return_service.mark_done(asked, ret)
        db.session.commit()
    except (ReturnError, return_service.RequestError) as error:
        db.session.rollback()
        return _json_error(str(error))
    message = "Credit note %s saved: %s credited to %s." % (ret.return_no, "{:,.2f}".format(ret.total_amount), ret.customer.name)
    extra = round(ret.total_amount - outstanding_before, 2)
    if extra > 0.004:
        message += " The invoice was already paid up, so %s stays as credit with the customer." % "{:,.2f}".format(extra)
    return jsonify(success=True, message=message, redirect=url_for("tally.returns_list" if asked else "tally.credit_new"))


@tally_bp.route("/tally/creditnote/<int:return_id>/cancel", methods=["POST"])
def credit_cancel(return_id):
    ret = SalesReturn.query.filter_by(id=return_id, is_deleted=False).first_or_404()
    reason = (request.form.get("reason") or "").strip()[:255]
    if len(reason) < 3:
        return _json_error("Write why the credit note is cancelled.")
    try:
        cancel_return(ret, reason)
        db.session.commit()
    except ReturnError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Credit note %s cancelled. The customer account and stock are back as before." % ret.return_no,
                   redirect=url_for("tally.r_daybook", type="Credit note"))
