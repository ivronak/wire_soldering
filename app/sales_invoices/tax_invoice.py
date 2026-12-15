# 6.3: TallyPrime jaisa Tax Invoice (client ke diye PDF ka dhaancha). Yahan sirf chhapne ka data banta hai, kuch save nahi hota.
# HSN / GST ka bantwara wahi hai jo GSTR-1 ka (accounts/gstr1.py), taaki bill aur return me paisa kabhi alag na ho.
from app.accounts import gstr1 as G
from app.accounts.tally_reports import inr
from app.amount_words import rupees_in_words
from app.models import State
from app.sales_invoices import einvoice
from app.tally.gst import company_gst
from app.tax import split_tax

# Letterhead print (templates/print_base.html) wali hi company detail. Company master banne par dono wahin se aayenge.
# Tally view ke "GST Details" me legal name / GSTIN bhara ho to wahi chalta hai.
COMPANY = {"name": "Nrupex Solder LLP", "gstin": "24ABAFN4751E1ZL", "email": "nrupexsolder@gmail.com", "phone": "+91 99250 24330",
           "address": "Plot No: 3, Opp. Kamla Amrut Pharma, At & Post: Irana, Ta: Kadi, Dist: Mehsana - 384440"}


def money(value):
    return inr(int(round((value or 0) * 100)))


def day(value):
    return "%d-%s-%s" % (value.day, value.strftime("%b"), value.strftime("%y")) if value else ""


def quantity(value):
    return "{:,.3f}".format(value).rstrip("0").rstrip(".")


def words(value):
    return rupees_in_words(value).replace("Rupees ", "INR ", 1)


def _state(name=None, code=None):
    # State master se (naam, GST code); na mile to jo pata hai wahi
    query = State.query.filter_by(is_deleted=False)
    row = query.filter_by(name=name).first() if name else query.filter_by(gst_state_code=code).first() if code else None
    return (row.name, row.gst_state_code) if row else (name or "", code or "")


def seller():
    # Apni company: naam, GSTIN, pata. Bill aur uske mail / WhatsApp message (tally/share.py) dono yahin se lete hain
    filled = company_gst()
    gstin = filled["gstin"] or COMPANY["gstin"]
    saved = State.query.get(int(filled["state_id"])) if filled["state_id"].isdigit() else None
    state, code = (saved.name, saved.gst_state_code) if saved else _state(code=gstin[:2])
    return dict(COMPANY, name=filled["legal_name"] or COMPANY["name"], gstin=gstin, state=state, state_code=code)


def _buyer(invoice):
    # Tally ke "Party Details" popup se bana bill ho to wahi (us din ki copy), warna customer master
    customer, saved = invoice.quotation.customer, invoice.party_details or {}
    gstin = saved.get("gstin") if "gstin" in saved else customer.gstin
    state, code = _state(name=saved.get("state") or (customer.state.name if customer.state else ""))
    return {"name": saved.get("mailing_name") or customer.name, "address": saved.get("address") if "address" in saved else customer.address,
            "gstin": gstin or "", "state": state, "state_code": code}


def _hsn(invoice):
    """HSN + GST rate ki ek line: taxable (charges ka hissa samet), IGST ya CGST / SGST. Raqam paise me."""
    doc = G._invoice_doc(invoice, {})
    rows = {}
    for row in G.hsn_summary([{"doc": doc, "slabs": doc["slabs"], "sign": 1}]):
        out = rows.setdefault((row["hsn"], row["rate"]), {"hsn": row["hsn"], "rate": row["rate"] or 0,
                                                          "taxable": 0, "igst": 0, "cgst": 0, "sgst": 0, "tax": 0})
        for key in ("taxable", "igst", "cgst", "sgst", "tax"):
            out[key] += row[key]
    lines = [rows[key] for key in sorted(rows, key=lambda k: (k[0], k[1] or 0))]
    total = {key: sum(line[key] for line in lines) for key in ("taxable", "igst", "cgst", "sgst", "tax")}
    return lines, total


def build(invoice):
    quote, sent = invoice.quotation, invoice.dispatch_details or {}
    items = []
    for line in invoice.lines:
        unit = line.product.base_unit.code if line.product.base_unit else ""
        items.append({"name": line.product.name, "note": line.product.code, "hsn": line.product.hsn_code or "", "qty": quantity(line.qty), "unit": unit,
                      "rate": money(line.rate), "disc": "%g %%" % line.discount_percent if line.discount_percent else "", "amount": money(line.net_value)})
    units = {item["unit"] for item in items}
    # Alag-alag unit (KG + PCS) ka jod matlab nahi rakhta, tab khaali
    total_qty = "%s %s" % (quantity(sum(line.qty for line in invoice.lines)), units.pop()) if len(units) == 1 else ""

    charges = [{"name": row["name"], "amount": ("(-)" if row["effect"] == "minus" else "") + money(row["amount"])} for row in invoice.charge_rows]
    if invoice.is_inter_state:
        taxes = [("IGST", invoice.tax_total)]
    else:
        cgst, sgst = split_tax(invoice.tax_total)
        taxes = [("CGST", cgst), ("SGST", sgst)]

    through = sent.get("through") or ""
    if sent.get("carrier"):
        through = "%s (%s)" % (through, sent["carrier"]) if through else sent["carrier"]
    lr = sent.get("lr_no") or ""
    if sent.get("lr_date"):
        lr = ("%s dt. %s" % (lr, sent["lr_date"])).strip()
    grid = [
        (("Invoice No.", invoice.invoice_no), ("Dated", day(invoice.invoice_date))),
        (("Delivery Note", ", ".join(c.challan_no for c in invoice.challans)), ("Mode/Terms of Payment", quote.payment_terms.name if quote.payment_terms else "")),
        (("Reference No. & Date.", "%s dt. %s" % (quote.quote_no, day(quote.quote_date))), ("Other References", "")),
        (("Buyer's Order No.", quote.customer_po_no or ""), ("Dated", day(quote.customer_po_date))),
        (("Dispatch Doc No.", sent.get("doc_no") or ""), ("Delivery Note Date", ", ".join(sorted({day(c.challan_date) for c in invoice.challans})))),
        (("Dispatched through", through), ("Destination", sent.get("destination") or "")),
        (("Bill of Lading/LR-RR No.", lr), ("Motor Vehicle No.", sent.get("vehicle") or "")),
    ]
    hsn, hsn_total = _hsn(invoice)
    return {"company": seller(),"buyer": _buyer(invoice), "grid": grid, "delivery_terms": quote.delivery_terms or "", "items": items,
            "total_qty": total_qty, "charges": charges, "taxes": [(name, money(amount)) for name, amount in taxes], "total": money(invoice.total_amount),
            "total_words": words(invoice.total_amount), "hsn": hsn, "hsn_total": hsn_total, "tax_words": words(invoice.tax_total),
            "inter": invoice.is_inter_state, "terms": quote.terms or "", "remarks": invoice.remarks or "",
            "irn": invoice.irn or "", "ack_no": invoice.ack_no or "", "ack_date": day(invoice.ack_date), "qr": einvoice.qr_image(invoice)}
