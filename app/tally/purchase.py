# Accounts T6: Tally ka Purchase Voucher (F9) aur Debit Note (Alt+F5) — Tally screen se, peeche wahi purana purchase bill / return ka hisaab.
# Tally me Purchase voucher "Receipt Note" (yahan GRN) ke against bharta hai: party -> GRN -> supplier invoice no -> rate / GST -> Accept (seedha Posted).
# Validation, stock (bill_to_stock / return_to_stock), voucher posting sab app/purchase_invoices aur app/purchase_returns ka purana code hai —
# yahan sirf screen ka JSON ko purane form-fields me badalna. Pehle ke Draft bills bhi yahin se post ho jaate hain. Permission: Purchase invoices / Purchase returns ka Edit.
import json
from datetime import datetime

from flask import jsonify, render_template, request, url_for
from werkzeug.datastructures import MultiDict

from app.accounts.gst_ledgers import preview_lines
from app.accounts.statement import dr_cr_text
from app.auth import service as auth_service
from app.extensions import db
from app.inventory.posting import InventoryError
from app.models import GRN, Charge, PurchaseInvoice, PurchaseReturn, TaxRate, Vendor
from app.production_orders.scheduler import today_ist
from app.purchase_invoices.posting import cancel_invoice, cancel_return, post_invoice
from app.purchase_invoices.routes import invoice_cancel_error, read_invoice_form, save_invoice
from app.purchase_returns.routes import read_return_form, return_cancel_error, save_return
from app.return_requests import service as return_service
from app.tally.returns import prefill
from app.tally.routes import shell_config, tally_bp
from app.tax import calc_tax, line_value


def _json_error(message, status=400):
    return jsonify(success=False, error=message), status


def _body():
    try:
        return json.loads(request.form.get("payload") or "{}")
    except ValueError:
        return {}


def _num(value):
    text = str(value if value is not None else "").strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _charges_into(form, rows):
    # Screen ke charge rows -> purane form ke charge_id_N / charge_amount_N / charge_effect_N
    index = 0
    for row in rows or []:
        if not row.get("charge") and not str(row.get("amount") or "").strip():
            continue
        form["charge_id_%d" % index] = str(row.get("charge") or "")
        form["charge_amount_%d" % index] = str(row.get("amount") or "")
        form["charge_effect_%d" % index] = str(row.get("effect") or "add")
        index += 1


def _charge_list():
    return [{"id": c.id, "label": c.name} for c in Charge.query.filter_by(is_deleted=False, is_active=True).order_by(Charge.name).all()]


def _net_charges(rows):
    net = 0.0
    for row in rows or []:
        amount = _num(row.get("amount"))
        if amount and amount > 0:
            net += -amount if row.get("effect") == "minus" else amount
    return round(net, 2)


# ---------------- Purchase voucher (F9) ----------------

def _party_data():
    """Vendor jinke GRN ka bill abhi nahi bana (QC poora, GRN Closed), aur jinke Draft bill post hone baaki hain."""
    parties = {}

    def party_of(vendor):
        return parties.setdefault(vendor.id, {"id": vendor.id, "label": vendor.name, "items": [],
                                              "bal": dr_cr_text(-(vendor.ledger.current_balance if vendor.ledger else 0))})

    for grn in GRN.query.filter(GRN.is_deleted == False, GRN.status == "Closed").order_by(GRN.id).all():
        if grn.billing_invoice is not None or grn.po is None or grn.po.vendor is None:
            continue
        info = grn.billing_data
        party_of(grn.po.vendor)["items"].append({"id": "g%d" % grn.id, "no": grn.grn_no, "right": info["po_no"], "date": grn.grn_date.isoformat(), "draft": False,
                                                 "inter": info["tax_type"] == "inter", "lines": info["lines"], "charges": []})
    for inv in PurchaseInvoice.query.filter_by(status="Draft", is_deleted=False).order_by(PurchaseInvoice.id).all():
        lines = [{"id": l.grn_line_id, "material": (l.raw_material.code + " " + l.raw_material.name) if l.raw_material else "", "lot": l.grn_line.batch_lot_no if l.grn_line else "",
                  "unit": l.unit.code if l.unit else "", "received": l.qty, "passed": 0, "rejected": 0, "rate": l.rate, "tax_id": l.tax_rate_id} for l in inv.lines]
        charges = [{"charge": c.charge_id, "label": c.charge.name if c.charge else "", "effect": c.effect, "amount": c.amount} for c in inv.charge_lines]
        party_of(inv.vendor)["items"].append({"id": "d%d" % inv.id, "no": inv.pi_no, "right": "Draft bill " + inv.vendor_invoice_no, "date": inv.invoice_date.isoformat(), "draft": True,
                                              "inter": inv.tax_type == "inter", "lines": lines, "charges": charges, "vendor_invoice_no": inv.vendor_invoice_no})
    return sorted(parties.values(), key=lambda p: p["label"].lower())


@tally_bp.route("/tally/purchase/new")
def purchase_new():
    taxes = [{"id": t.id, "label": ("%g" % t.rate_percent) + "%", "pct": t.rate_percent} for t in TaxRate.query.filter_by(is_deleted=False, is_active=True).order_by(TaxRate.rate_percent).all()]
    data = {"parties": _party_data(), "taxes": taxes, "charges": _charge_list(), "today": today_ist().isoformat(),
            "urls": {"preview": url_for("tally.purchase_preview"), "save": url_for("tally.purchase_create")}}
    return render_template("tally_purchase.html", p=data, config=shell_config(back=url_for("tally.gateway")))


@tally_bp.route("/tally/purchase/preview", methods=["POST"])
def purchase_preview():
    # Bina save kiye total (wahi calc_tax jo bill banate waqt chalta hai)
    body = _body()
    try:
        tax_lines = []
        for row in body.get("lines") or []:
            qty, rate, pct = _num(row.get("qty")), _num(row.get("rate")), _num(row.get("pct"))
            if qty is None or rate is None or pct is None or rate < 0:
                continue
            tax_lines.append((line_value(qty, rate), pct))
        result = calc_tax(tax_lines, _net_charges(body.get("charges")))
        gst_rows = preview_lines("input", bool(body.get("inter")), result["tax_total"], tax_lines, _net_charges(body.get("charges")))
        return jsonify(success=True, items_total=result["items_total"], charges_net=result["charges_net"], tax_total=result["tax_total"], gst=gst_rows,
                       grand_total=result["grand_total"], inter=bool(body.get("inter")), lines=[l["value"] for l in result["lines"]])
    except (TypeError, ValueError):
        return _json_error("Enter valid numbers.")


@tally_bp.route("/tally/purchase/new", methods=["POST"])
def purchase_create():
    body = _body()
    item = str(body.get("item") or "")
    try:
        invoice_date = datetime.strptime(str(body.get("date") or ""), "%Y-%m-%d").date()
    except ValueError:
        return _json_error("Enter a valid voucher date.")
    if invoice_date > today_ist():
        return _json_error("The voucher date cannot be in the future.")
    try:
        if item.startswith("d"):                                   # pehle ka Draft bill: seedha post
            invoice = PurchaseInvoice.query.filter_by(id=int(item[1:]), status="Draft", is_deleted=False).first()
            if invoice is None:
                return _json_error("This draft bill was not found. Reload the screen.")
            post_invoice(invoice)
            invoice.posted_by_id = auth_service.actor_id()
        else:
            form = MultiDict({"grn_id": item[1:] if item.startswith("g") else "", "vendor_invoice_no": str(body.get("supplier_no") or ""),
                              "invoice_date": invoice_date.isoformat(), "remarks": str(body.get("narration") or "")[:255]})
            for index, row in enumerate(body.get("lines") or []):
                form["grn_line_id_%d" % index] = str(row.get("id"))
                form["rate_%d" % index] = str(row.get("rate") or "")
                form["tax_rate_id_%d" % index] = str(row.get("tax") or "")
            _charges_into(form, body.get("charges"))
            data, error = read_invoice_form(form)
            if error:
                return _json_error(error)
            invoice = save_invoice(data, True)
        db.session.commit()
    except InventoryError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Purchase voucher %s saved: %s added to %s's payable." % (invoice.pi_no, "{:,.2f}".format(invoice.total_amount), invoice.vendor.name),
                   redirect=url_for("tally.purchase_new"))


@tally_bp.route("/tally/purchase/<int:invoice_id>/cancel", methods=["POST"])
def purchase_cancel(invoice_id):
    invoice = PurchaseInvoice.query.filter_by(id=invoice_id, is_deleted=False).first_or_404()
    if len((request.form.get("reason") or "").strip()) < 3:
        return _json_error("Write why the bill is cancelled.")
    error = invoice_cancel_error(invoice)
    if error:
        return _json_error(error)
    cancel_invoice(invoice)
    invoice.cancelled_by_id = auth_service.actor_id()
    db.session.commit()
    return jsonify(success=True, message="Bill %s cancelled. The payable was reversed and the GRN can be billed again." % invoice.pi_no,
                   redirect=url_for("tally.r_daybook", type="Purchase"))


# ---------------- Debit note (Alt+F5) ----------------

@tally_bp.route("/tally/debitnote/new")
def debit_new():
    invoices = []
    for inv in PurchaseInvoice.query.filter_by(status="Posted", is_deleted=False).order_by(PurchaseInvoice.id.desc()).all():
        if not inv.can_return:
            continue
        invoices.append({"id": inv.id, "label": inv.pi_no, "right": inv.vendor.name, "date": inv.invoice_date.isoformat(), "supplier_no": inv.vendor_invoice_no,
                         "inter": inv.tax_type == "inter", "lines": [l.return_info for l in inv.lines if l.returnable_qty > 0]})
    data = {"invoices": invoices, "charges": _charge_list(), "today": today_ist().isoformat(), "prefill": prefill("purchase"),
            "urls": {"preview": url_for("tally.debit_preview"), "save": url_for("tally.debit_create")}}
    return render_template("tally_debit.html", d=data, config=shell_config(back=url_for("tally.gateway")))


@tally_bp.route("/tally/debitnote/preview", methods=["POST"])
def debit_preview():
    body = _body()
    try:
        tax_lines = []
        for row in body.get("lines") or []:
            qty = (_num(row.get("passed")) or 0) + (_num(row.get("rejected")) or 0)
            if qty <= 0:
                continue
            rate, disc, pct = _num(row.get("rate")) or 0, _num(row.get("disc")) or 0, _num(row.get("pct")) or 0
            tax_lines.append((round(qty * rate * (1 - disc / 100), 2), pct))
        result = calc_tax(tax_lines, _net_charges(body.get("charges")))
        gst_rows = preview_lines("input", bool(body.get("inter")), result["tax_total"], tax_lines, _net_charges(body.get("charges")))
        return jsonify(success=True, items_total=result["items_total"], charges_net=result["charges_net"], tax_total=result["tax_total"], gst=gst_rows,
                       grand_total=result["grand_total"], inter=bool(body.get("inter")))
    except (TypeError, ValueError):
        return _json_error("Enter valid numbers.")


@tally_bp.route("/tally/debitnote/new", methods=["POST"])
def debit_create():
    body = _body()
    try:
        return_date = datetime.strptime(str(body.get("date") or ""), "%Y-%m-%d").date()
    except ValueError:
        return _json_error("Enter a valid voucher date.")
    if return_date > today_ist():
        return _json_error("The voucher date cannot be in the future.")
    form = MultiDict({"invoice_id": str(body.get("invoice") or ""), "return_date": return_date.isoformat(), "reason": str(body.get("reason") or "")})
    for index, (line_id, row) in enumerate((body.get("lines") or {}).items()):
        form["invoice_line_id_%d" % index] = str(line_id)
        form["qty_%d" % index] = str(row.get("passed") or "")
        form["rejected_qty_%d" % index] = str(row.get("rejected") or "")
    _charges_into(form, body.get("charges"))
    data, error = read_return_form(form)
    if error:
        return _json_error(error)
    try:
        # Store ki request se bana rahe hain to pehle dekho wo abhi baaki hai aur isi bill ki hai
        asked = return_service.open_request(int(body["request"]), "purchase", data["invoice"].id) if body.get("request") else None
        purchase_return = save_return(data)
        if asked:
            return_service.mark_done(asked, purchase_return)
        db.session.commit()
    except (InventoryError, return_service.RequestError) as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Debit note %s saved. %s will credit you %s." % (purchase_return.pr_no, data["invoice"].vendor.name, "{:,.2f}".format(data["total_amount"])),
                   redirect=url_for("tally.returns_list" if asked else "tally.debit_new"))


@tally_bp.route("/tally/debitnote/<int:return_id>/cancel", methods=["POST"])
def debit_cancel(return_id):
    purchase_return = PurchaseReturn.query.filter_by(id=return_id, is_deleted=False).first_or_404()
    if len((request.form.get("reason") or "").strip()) < 3:
        return _json_error("Write why the debit note is cancelled.")
    error = return_cancel_error(purchase_return)
    if error:
        return _json_error(error)
    cancel_return(purchase_return)
    purchase_return.cancelled_by_id = auth_service.actor_id()
    db.session.commit()
    return jsonify(success=True, message="Debit note %s cancelled. The credit was taken back and the quantity can be returned again." % purchase_return.pr_no,
                   redirect=url_for("tally.r_daybook", type="Debit note"))
