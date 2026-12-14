# 3.6: GST rate "is tareekh se lagu". Sales bill ki tareekh se rate chunta hai; bill line par us rate ki id copy hoti hai,
# isliye baad me yahan kuch bhi badle, purana bill nahi badalta. Table: gst_rate_changes. Kharid par rate supplier ke bill se haath se chunte hain.
from datetime import date

from app.extensions import db
from app.models import (GstRateChange, PurchaseInvoiceLine, PurchaseOrderLine, QuotationLine, SalesInvoice, SalesInvoiceLine)

BASE_DATE = date(2017, 7, 1)      # GST isi din se shuru; "shuru se" wali line ki tareekh


def changes(product_id):
    return (GstRateChange.query.filter_by(product_id=product_id, is_deleted=False)
            .order_by(GstRateChange.applicable_from, GstRateChange.id).all())


def _on(rows, day):
    # Us din lagu line: sabse aakhri jiski tareekh us din tak ki ho
    chosen = rows[0]
    for row in rows:
        if row.applicable_from <= day:
            chosen = row
    return chosen


def rate_for(product, day):
    """Product ka TaxRate us din. Tareekh wali line na ho to Product master ka."""
    rows = changes(product.id)
    return _on(rows, day).tax_rate if rows else product.tax_rate


def line_rate_id(quotation_line, day):
    """Invoice line ka GST: product par tareekh wala rate ho to bill ki tareekh ka, warna pehle jaisa quotation wala."""
    rows = changes(quotation_line.product_id)
    return _on(rows, day).tax_rate_id if rows else quotation_line.tax_rate_id


def line_percent(quotation_line, day):
    rows = changes(quotation_line.product_id)
    rate = _on(rows, day).tax_rate if rows else quotation_line.tax_rate
    return rate.rate_percent if rate else 0


def dated_percents(quotation_line):
    # Screen ke JS ke liye [[tareekh, %], ...] purani se nayi; bill ki tareekh badalte hi sahi % dikhe
    rows = changes(quotation_line.product_id)
    if not rows:
        return [["", line_percent(quotation_line, BASE_DATE)]]
    return [[row.applicable_from.isoformat(), row.tax_rate.rate_percent] for row in rows]


def set_change(product, day, tax_rate):
    """Is tareekh se ye rate. Pehli baar purana (master wala) rate 'shuru se' line banta hai. Return: nayi line."""
    rows = changes(product.id)
    if not rows:
        db.session.add(GstRateChange(product_id=product.id, applicable_from=BASE_DATE, tax_rate_id=product.tax_rate_id))
    for row in rows:
        if row.applicable_from == day:
            row.is_deleted = True
    new = GstRateChange(product_id=product.id, applicable_from=day, tax_rate_id=tax_rate.id)
    db.session.add(new)
    db.session.flush()
    return new


def remove_change(row):
    # Aakhri badlav hat gaya to "shuru se" wali line bhi hatao: product phir apne master rate par
    row.is_deleted = True
    db.session.flush()
    left = changes(row.product_id)
    if len(left) == 1 and left[0].applicable_from == BASE_DATE:
        left[0].is_deleted = True


def clear(product_id):
    for row in changes(product_id):
        row.is_deleted = True


def bills_on_or_after(product_id, day, tax_rate_id):
    """Is tareekh ke ya baad ke bill jo doosre rate par ban chuke hain (wo nahi badlenge, sirf batane ke liye)."""
    return (db.session.query(SalesInvoice.id).join(SalesInvoiceLine, SalesInvoiceLine.invoice_id == SalesInvoice.id)
            .join(QuotationLine, QuotationLine.id == SalesInvoiceLine.quotation_line_id)
            .filter(QuotationLine.product_id == product_id, SalesInvoice.invoice_date >= day, SalesInvoice.is_deleted == False,    # noqa: E712
                    SalesInvoice.status != "Cancelled", SalesInvoiceLine.tax_rate_id != tax_rate_id)
            .distinct().count())


def slab_in_use(tax_rate_id):
    # Kisi document ya tareekh wali line par laga slab: uska % badalna = purane bill badalna
    for model in (SalesInvoiceLine, QuotationLine, PurchaseOrderLine, PurchaseInvoiceLine, GstRateChange):
        if db.session.query(model.id).filter(model.tax_rate_id == tax_rate_id).first() is not None:
            return True
    return False
