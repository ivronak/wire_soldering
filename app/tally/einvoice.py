# 6.5: Tally view ka "e-Invoice Details" screen (Sales voucher par Ctrl+I). Jaanch aur save app/sales_invoices/einvoice.py me.
# Permission: Invoices ka Edit (auth/guard_map.py).
from flask import jsonify, render_template, request, url_for

from app.extensions import db
from app.models import SalesInvoice, Voucher
from app.sales_invoices import einvoice as E
from app.sales_invoices import tax_invoice
from app.tally.routes import allowed, shell_config, tally_bp


def _back_url(invoice):
    # Sales voucher ka screen; wo dekhne ka haq na ho to Tax Invoice
    voucher = Voucher.query.filter_by(source_type="sales_invoice", source_id=invoice.id, reverses_voucher_id=None).first()
    if voucher is not None and allowed("tally.voucher_view"):
        return url_for("tally.voucher_view", voucher_id=voucher.id)
    return url_for("sales_invoices.invoices_print", invoice_id=invoice.id, format="tally")


@tally_bp.route("/tally/einvoice/<int:invoice_id>")
def einvoice(invoice_id):
    invoice = db.get_or_404(SalesInvoice, invoice_id)
    back = _back_url(invoice)
    return render_template("tally_einvoice.html", inv=invoice, back=back, config=shell_config(back=back),
                           ack_date=invoice.ack_date.strftime("%d-%m-%Y") if invoice.ack_date else "",
                           save_url=url_for("tally.einvoice_save", invoice_id=invoice.id))


@tally_bp.route("/tally/einvoice/<int:invoice_id>/save", methods=["POST"])
def einvoice_save(invoice_id):
    invoice = db.get_or_404(SalesInvoice, invoice_id)
    try:
        E.save(invoice, request.form, tax_invoice.seller()["gstin"])
    except E.EInvoiceError as error:
        db.session.rollback()
        return jsonify(success=False, error=str(error))
    db.session.commit()
    message = "e-Invoice details saved for %s." % invoice.invoice_no if invoice.irn else "e-Invoice details removed from %s." % invoice.invoice_no
    return jsonify(success=True, message=message, redirect=_back_url(invoice))
