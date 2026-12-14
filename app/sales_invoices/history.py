# 5.9: bill banate waqt "ye item pichhli baar kis rate (aur margin) par diya tha". Tally Sales voucher (app/tally/sales.py) isse padhta hai.
# Sirf Posted bill ginte hain (Cancelled aur "Waiting approval" me rate abhi diya hi nahi maana). Kuch likhta / badalta nahi.
from app.accounts.stock_summary import cost_of, invoice_parts
from app.extensions import db
from app.models import QuotationLine, SalesInvoice, SalesInvoiceLine

SHOWN = 5      # popup me har hisse me itne purane bill


def sales_of(product_ids):
    """{product_id: [(bill_line, bill), ...]} naya bill pehle."""
    rows = (db.session.query(SalesInvoiceLine, SalesInvoice, QuotationLine.product_id)
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
            .join(QuotationLine, QuotationLine.id == SalesInvoiceLine.quotation_line_id)
            .filter(SalesInvoice.status == "Posted", SalesInvoice.is_deleted == False, QuotationLine.product_id.in_(set(product_ids)))
            .order_by(SalesInvoice.invoice_date.desc(), SalesInvoice.id.desc(), SalesInvoiceLine.id.desc())
            .all())
    found = {}
    for line, invoice, product_id in rows:
        found.setdefault(product_id, []).append((line, invoice))
    return found


def _row(line, invoice, with_margin):
    day = invoice.invoice_date
    row = {"date": "%d-%s-%s" % (day.day, day.strftime("%b"), day.strftime("%y")), "no": invoice.invoice_no,
           "party": invoice.quotation.customer.name, "qty": line.qty, "rate": line.rate, "disc": line.discount_percent or 0}
    if with_margin:
        # Margin = (bill ki value, GST ke bina - us maal ki cost) / value. Stock Summary ke F7 wala hi hisaab
        net, cost = line.net_value, cost_of(invoice_parts(invoice, line))
        row["margin"] = round((net - cost) * 100 / net, 2) if net and cost else None
    return row


def last_rates(sales, customer_id, with_margin):
    """Ek item ke bill (sales_of se) -> {"party": is customer ke, "others": baaki customers ke}. Margin sirf maangne par jata hai,
    warna cost ka andaza browser tak pahunchta hi nahi."""
    out = {"party": [], "others": []}
    for line, invoice in sales:
        bucket = out["party" if invoice.quotation.customer_id == customer_id else "others"]
        if len(bucket) < SHOWN:
            bucket.append(_row(line, invoice, with_margin))
    return out
