# 6.5: e-Invoice ki detail (IRN, Ack No., Ack Date, Signed QR) — sarkari portal se user haath se laata hai, yahan jaanch kar save hoti hai.
# Koi GST API nahi. Signed QR ek JWT text hota hai; uske andar bill number / total hote hain, unse pakadte hain ki kisi aur bill ka QR na chipak jaye.
# (QR ka sarkari signature verify nahi karte — uske liye NIC ki public key chahiye.)
import base64
import json
import re
from datetime import datetime

import segno

from app.extensions import db
from app.models import SalesInvoice
from app.production_orders.scheduler import today_ist

MAX_QR = 2300            # isse lamba text ek QR me saaf nahi chhapta
DATE_FORMATS = ("%d-%m-%Y", "%d-%m-%y", "%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y", "%Y-%m-%d")


class EInvoiceError(Exception):
    pass


def qr_fields(text):
    """Signed QR text -> uske andar ki detail (dict). JWT na ho to EInvoiceError."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", text):
        raise EInvoiceError("This is not the signed QR text. Copy the whole Signed QR Code value from the e-Invoice portal.")
    if len(text) > MAX_QR:
        raise EInvoiceError("This text is too long for a QR code. Paste the Signed QR Code, not the signed invoice.")
    try:
        part = text.split(".")[1]
        payload = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)).decode("utf-8"))
        data = payload.get("data", payload)
        return json.loads(data) if isinstance(data, str) else dict(data)
    except (ValueError, TypeError, AttributeError):
        raise EInvoiceError("The signed QR text could not be read. Copy it again, without cutting any part.")


def _date(text):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def save(invoice, form, seller_gstin):
    """form = {"qr", "irn", "ack_no", "ack_date"} (text). Sab khaali = detail hata do. Commit caller karta hai."""
    if invoice.status != "Posted" or invoice.is_deleted:
        raise EInvoiceError("e-Invoice details can be entered only on a posted bill.")
    qr = re.sub(r"\s+", "", form.get("qr") or "")                    # paste me aayi nayi line / space hata do
    irn = (form.get("irn") or "").strip().lower()
    ack_no = (form.get("ack_no") or "").strip()
    date_text = (form.get("ack_date") or "").strip()
    ack_date = _date(date_text) if date_text else None
    if date_text and ack_date is None:
        raise EInvoiceError("Type the Ack date as DD-MM-YYYY.")

    if qr:
        fields = qr_fields(qr)
        doc_no = str(fields.get("DocNo") or "")
        if doc_no and doc_no.lower() != invoice.invoice_no.lower():
            raise EInvoiceError("This QR is for bill %s, not %s." % (doc_no, invoice.invoice_no))
        total = fields.get("TotInvVal")
        try:
            differs = total is not None and abs(float(total) - invoice.total_amount) > 1          # portal round off kar sakta hai
        except (TypeError, ValueError):
            differs = False
        if differs:
            raise EInvoiceError("The total in this QR (%s) does not match the bill total (%.2f)." % (total, invoice.total_amount))
        gstin = str(fields.get("SellerGstin") or "").upper()
        if gstin and seller_gstin and gstin != seller_gstin.upper():
            raise EInvoiceError("The seller GSTIN in this QR (%s) is not the GSTIN printed on the bill (%s)." % (gstin, seller_gstin))
        inside = str(fields.get("Irn") or "").lower()
        if inside and irn and inside != irn:
            raise EInvoiceError("The IRN typed here is different from the IRN inside the QR.")
        irn = irn or inside                                            # QR me hai to type karne ki zaroorat nahi
        ack_date = ack_date or _date(str(fields.get("IrnDt") or "")[:10])

    if (qr or ack_no or ack_date) and not irn:
        raise EInvoiceError("IRN is required.")
    if irn and not re.fullmatch(r"[0-9a-f]{64}", irn):
        raise EInvoiceError("IRN must be exactly 64 letters and digits (0-9, a-f).")
    if ack_no and not re.fullmatch(r"\d{1,20}", ack_no):
        raise EInvoiceError("Ack No. must have digits only.")
    if ack_date and not (invoice.invoice_date <= ack_date <= today_ist()):
        raise EInvoiceError("Ack date must be between the bill date and today.")
    if irn and SalesInvoice.query.filter(db.func.lower(SalesInvoice.irn) == irn, SalesInvoice.id != invoice.id).first():
        raise EInvoiceError("This IRN is already on another bill.")

    invoice.irn, invoice.ack_no, invoice.ack_date, invoice.signed_qr = irn or None, ack_no or None, ack_date, qr or None


def qr_image(invoice):
    """Bill par chhapne ke liye QR (SVG data URI), ya khaali."""
    if not invoice.signed_qr:
        return ""
    return segno.make(invoice.signed_qr, error="m", micro=False).svg_data_uri(scale=4, border=2)
