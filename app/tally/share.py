# 6.4: Tally jaisa Share (Alt+M) — E-mail / WhatsApp. Yahan sirf "kisko aur kya likhna hai" banta hai.
# Server khud kuch nahi bhejta: static/js/share.js user ka apna mail app / WhatsApp kholta hai, Send user hi dabata hai.
# File apne aap nahi judti (mail / WhatsApp link se attachment nahi jata), isliye dabbe me "Save PDF / Excel" button hai.
from app.accounts import tally_reports as TR
from app.accounts.billrefs import party_of
from app.tally.routes import tally_bp

BILL_LINES = 15          # mail / WhatsApp ka link lamba nahi ho sakta, isliye itne hi bill; baaki ki ginti likhte hain


def _bill_helpers():
    # andar import: tax_invoice -> tally.gst -> tally.reports -> yahi file, upar import karein to chakkar ban jata hai
    from app.sales_invoices import tax_invoice
    return tax_invoice


def _info(party, subject, lines, excel=False, pdf_url=None):
    seller = _bill_helpers().seller()["name"]
    message = "\n".join(["Dear %s," % party.name if party is not None else "Dear Sir / Madam,", ""] + lines + ["", "Regards,", seller])
    return {"email": (party.email or "") if party is not None else "", "phone": (party.mobile or "") if party is not None else "",
            "subject": "%s - %s" % (subject, seller), "message": message, "excel": excel, "pdf_url": pdf_url}


def invoice_info(invoice, pdf_url=None):
    """Tally jaisa Tax Invoice bhejne ke liye. pdf_url = jahan se PDF save hoga (bill ke print page par ye None)."""
    tax_invoice = _bill_helpers()
    lines = ["Please find our Tax Invoice %s dated %s for INR %s." % (invoice.invoice_no, tax_invoice.day(invoice.invoice_date), tax_invoice.money(invoice.total_amount))]
    if invoice.due_on:
        lines.append("Due date: %s." % tax_invoice.day(invoice.due_on))
    return _info(invoice.quotation.customer, "Tax Invoice %s" % invoice.invoice_no, lines, pdf_url=pdf_url)


def report_info(title, period, ledger=None, bills=None, balance=None, closing=None):
    """Kisi report ke liye. ledger party ka ho to uska naam / e-mail / mobile; bills do to baaki bill message me hi likh jate hain
    (bina file jode bhi party ko list mil jati hai)."""
    tax_invoice = _bill_helpers()
    found = party_of(ledger) if ledger is not None else None
    party = found[1] if found else None
    subject = "%s %s" % (title, period) if ledger is None else "%s - %s (%s)" % (title, ledger.name, period)
    lines = ["Please find attached %s, %s." % (title if ledger is None else "%s of %s" % (title, ledger.name), period)]
    if bills is not None and party is not None:
        open_bills = [b for b in bills if b["pending"]]
        if open_bills:
            lines = ["Pending bills, %s:" % period]
            for number, b in enumerate(open_bills[:BILL_LINES], 1):
                parts = ["%d. %s" % (number, b["ref"])]
                if b["date"]:
                    parts.append(tax_invoice.day(b["date"]))
                parts.append("INR " + TR.dr_cr(b["pending"]))
                if b["due"]:
                    parts.append("due %s" % tax_invoice.day(b["due"]))
                lines.append(" | ".join(parts))
            if len(open_bills) > BILL_LINES:
                lines.append("... and %d more." % (len(open_bills) - BILL_LINES))
            lines.append("")
            lines.append("Net balance: INR %s" % TR.dr_cr(balance))
    elif closing is not None and party is not None:
        lines.append("Closing balance: INR %s" % TR.dr_cr(closing))
    return _info(party, subject, lines, excel=True)


@tally_bp.context_processor
def inject_share():
    # Jis report ne apna "share" nahi diya, uske liye template title + period se yahi bana leta hai
    return {"share_default": report_info}
