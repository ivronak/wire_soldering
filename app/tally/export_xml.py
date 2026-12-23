# 8.2: CA ko Tally file. Ledgers / groups aur vouchers ko TallyPrime ke import wale XML me badalta hai.
# CA apne Tally me do file Import kare: pehle 1-masters.xml (Alt+O > Masters), phir 2-vouchers.xml (Alt+O > Transactions).
# Dono ek zip me aati hain. Ye sirf PADHTA hai — ERP ka koi data nahi badalta; bas audit log me likhta hai ki data bahar gaya.
# Kya jata hai: user ke banaye groups, saare ledgers (opening balance, GSTIN, address), chune hue period ke saare vouchers
# (cheque no. samet). Kya NAHI jata: bill-wise detail, stock item / quantity, voucher ke andar ke GST ke alag columns — voucher sirf
# ledger Dr / Cr ke roop me jaata hai, isliye CA ke Tally me Trial Balance, P&L, Balance Sheet milenge.
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date

from flask import Response, abort, render_template, request, url_for

from app.auth import service as auth_service
from app.extensions import db
from app.models import ChartOfAccountsGroup, Ledger, Voucher
from app.production_orders.scheduler import today_ist
from app.tally.routes import COMPANY, current_period, shell_config, tally_bp

# Hamare system groups ke naam jahan TallyPrime ke asli naam se alag hain (baaki same hain, Tally naam ke case ka farak nahi maanta)
TALLY_GROUP = {"Loans": "Loans (Liability)", "Misc. Expenses (ASSET)": "Misc Expenses (ASSET)", "Cash-in-hand": "Cash-in-Hand",
               # Tally me inventory chalu ho to Stock-in-Hand group ka ledger voucher me use nahi ho sakta (laptop par dummy company me dekha),
               # aur hamari books me khareed / bikri seedhe Stock-in-hand ledger me jaati hai. Isliye ye ledger "Current Assets" me bhejte hain.
               "Stock-in-hand": "Current Assets"}
VOUCHER_TYPE = {"Credit note": "Credit Note", "Debit note": "Debit Note", "Opening": "Journal"}       # Opening voucher Tally me Journal ban kar jaata hai
PARTY_GROUPS = ("Sundry Debtors", "Sundry Creditors")
GST_START = "20170701"                                                                             # GST ki shuruaat; registration "applicable from" ke liye
BAD_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")                                # XML me allowed nahi, Tally import tod deta hai


def _text(value):
    return BAD_CHARS.sub("", str(value)).strip()


def _day(value):
    return value.strftime("%Y%m%d")


def _money(value):
    return "%.2f" % round(float(value or 0), 2)


def _add(parent, tag, value=None, **attrs):
    node = ET.SubElement(parent, tag, {k: _text(v) for k, v in attrs.items()})
    if value is not None:
        node.text = _text(value)
    return node


def _add_name(node, name):
    # TallyPrime import master ka naam sirf attribute se nahi padhta; child element me bhi chahiye
    # (warna "Master name is missing" error aata hai). Tally ke apne export jaisa: LANGUAGENAME.LIST > NAME.LIST > NAME
    lang = _add(node, "LANGUAGENAME.LIST")
    _add(_add(lang, "NAME.LIST", TYPE="String"), "NAME", name)
    _add(lang, "LANGUAGEID", "1033")


def _envelope(report):
    # Tally import ka dhancha: ENVELOPE > BODY > IMPORTDATA > REQUESTDATA. report = "All Masters" / "Vouchers"
    root = ET.Element("ENVELOPE")
    _add(_add(root, "HEADER"), "TALLYREQUEST", "Import Data")
    importdata = _add(_add(root, "BODY"), "IMPORTDATA")
    _add(_add(importdata, "REQUESTDESC"), "REPORTNAME", report)
    return root, _add(importdata, "REQUESTDATA")


def _message(data):
    return _add(data, "TALLYMESSAGE", **{"xmlns:UDF": "TallyUDF"})


def _to_bytes(root):
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _group_name(group):
    return TALLY_GROUP.get(group.name, group.name)


def _party_kind(group):
    """Group (ya uske upar ke kisi group) ka naam Sundry Debtors / Creditors ho to wahi naam, warna None."""
    seen = 0
    while group is not None and seen < 20:
        if group.name in PARTY_GROUPS:
            return group.name
        group, seen = group.parent, seen + 1
    return None


def _groups():
    """Sirf user ke banaye groups (system wale Tally me pehle se hote hain), parent pehle aur child baad me."""
    own = ChartOfAccountsGroup.query.filter_by(is_deleted=False, is_system=False).order_by(ChartOfAccountsGroup.id).all()
    ordered, names = [], set()
    pending = list(own)
    while pending:
        moved = False
        for group in list(pending):
            if group.parent is None or group.parent.is_system or group.parent_id in names or group.parent.is_deleted:
                ordered.append(group)
                names.add(group.id)
                pending.remove(group)
                moved = True
        if not moved:
            ordered += pending            # gol-gol parent ho to bhi file bane, Tally apna error dikha dega
            break
    return ordered


def masters_xml():
    root, data = _envelope("All Masters")
    for group in _groups():
        node = _add(_message(data), "GROUP", NAME=group.name, RESERVEDNAME="")
        _add(node, "PARENT", _group_name(group.parent) if group.parent else "")
        _add_name(node, group.name)
    for ledger in Ledger.query.order_by(Ledger.id).all():
        node = _add(_message(data), "LEDGER", NAME=ledger.name, RESERVEDNAME="")
        _add(node, "PARENT", _group_name(ledger.group))
        _add_name(node, ledger.name)
        if _party_kind(ledger.group) and ledger.bill_by_bill is not None:
            _add(node, "ISBILLWISEON", "Yes" if ledger.bill_by_bill else "No")
        if ledger.phone:
            _add(node, "LEDGERPHONE", ledger.phone)
        if ledger.gstin:
            _add(node, "PARTYGSTIN", ledger.gstin)
        if ledger.mailing_name or ledger.pincode or ledger.country:
            mail = _add(node, "LEDMAILINGDETAILS.LIST")
            _add(mail, "APPLICABLEFROM", GST_START)
            if ledger.mailing_name:
                _add(mail, "MAILINGNAME", ledger.mailing_name)
            if ledger.pincode:
                _add(mail, "PINCODE", ledger.pincode)
            _add(mail, "COUNTRY", ledger.country or "India")
        if ledger.gstin or ledger.gst_reg_type:
            reg = _add(node, "LEDGSTREGDETAILS.LIST")
            _add(reg, "APPLICABLEFROM", GST_START)
            _add(reg, "GSTREGISTRATIONTYPE", ledger.gst_reg_type or "Regular")
            if ledger.gstin:
                _add(reg, "GSTIN", ledger.gstin)
            if ledger.place_of_supply:
                _add(reg, "PLACEOFSUPPLY", ledger.place_of_supply)
        opening = float(ledger.opening_balance or 0)
        if opening:
            _add(node, "OPENINGBALANCE", _money(-opening if ledger.opening_balance_type == "Dr" else opening))      # Tally me Dr = minus
    return _to_bytes(root)


def vouchers_in(first, last):
    return (Voucher.query.filter(Voucher.voucher_date >= first, Voucher.voucher_date <= last)
            .order_by(Voucher.voucher_date, Voucher.id).all())


def vouchers_xml(first, last):
    root, data = _envelope("Vouchers")
    count = 0
    for voucher in vouchers_in(first, last):
        entries = [e for e in voucher.entries if float(e.amount or 0) > 0]
        if not entries:
            continue
        vtype = VOUCHER_TYPE.get(voucher.voucher_type, voucher.voucher_type)
        node = _add(_message(data), "VOUCHER", VCHTYPE=vtype, ACTION="Create", OBJVIEW="Accounting Voucher View")
        _add(node, "DATE", _day(voucher.voucher_date))
        _add(node, "VOUCHERTYPENAME", vtype)
        _add(node, "VOUCHERNUMBER", voucher.voucher_no)
        party = next((e.ledger for e in entries if _party_kind(e.ledger.group)), None)
        if party is not None:
            _add(node, "PARTYLEDGERNAME", party.name)
        if voucher.narration:
            _add(node, "NARRATION", voucher.narration)
        _add(node, "PERSISTEDVIEW", "Accounting Voucher View")
        cheque = voucher.instrument
        cheque_used = False
        for entry in entries:
            debit = entry.side == "Dr"
            line = _add(node, "ALLLEDGERENTRIES.LIST")
            _add(line, "LEDGERNAME", entry.ledger.name)
            _add(line, "ISDEEMEDPOSITIVE", "Yes" if debit else "No")
            _add(line, "AMOUNT", _money(-float(entry.amount) if debit else float(entry.amount)))      # Tally: Dr = minus, Cr = plus
            if cheque is not None and not cheque_used and entry.ledger_id == cheque.ledger_id:
                bank = _add(line, "BANKALLOCATIONS.LIST")
                _add(bank, "DATE", _day(voucher.voucher_date))
                _add(bank, "INSTRUMENTDATE", _day(cheque.instrument_date or voucher.voucher_date))
                _add(bank, "INSTRUMENTNUMBER", cheque.instrument_no)
                _add(bank, "TRANSACTIONTYPE", "Cheque")
                _add(bank, "AMOUNT", _money(-float(entry.amount) if debit else float(entry.amount)))
                cheque_used = True
        count += 1
    return _to_bytes(root), count


README = """Nrupex ERP -> TallyPrime import files
Period: {first} to {last}

1. Open the company in TallyPrime (try a dummy company first).
2. Import the masters:  Alt+O (Import) > Masters, file 1-masters.xml. Keep "Ignore duplicates".
3. Import the vouchers: Alt+O (Import) > Transactions (Vouchers), file 2-vouchers.xml.
4. Check Trial Balance in Tally against the Trial Balance in the ERP for the same period.

Vouchers come over as ledger entries only. Bill-wise details, stock items and quantities are not included.
"""


def package(first, last):
    """(zip bytes, voucher ginti): 1-masters.xml + 2-vouchers.xml + README."""
    vouchers, count = vouchers_xml(first, last)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("1-masters.xml", masters_xml())
        archive.writestr("2-vouchers.xml", vouchers)
        archive.writestr("README.txt", README.format(first=first.isoformat(), last=last.isoformat()))
    return buffer.getvalue(), count


def _period_from_request():
    first_default, last_default = current_period(today_ist())
    try:
        first = date.fromisoformat(request.args.get("from") or first_default.isoformat())
        last = date.fromisoformat(request.args.get("to") or last_default.isoformat())
    except ValueError:
        abort(400)
    if first > last:
        abort(400)
    return first, last


@tally_bp.route("/tally/export/tally")
def export_tally():
    first, last = _period_from_request()
    today = today_ist()
    return render_template("tally_export_tally.html", company=COMPANY, first=first, last=last, today=today, vouchers=len(vouchers_in(first, last)),
                           ledgers=Ledger.query.count(), groups=len(_groups()), file_url=url_for("tally.export_tally_file"),
                           config=shell_config())


@tally_bp.route("/tally/export/tally/file")
def export_tally_file():
    first, last = _period_from_request()
    content, count = package(first, last)
    auth_service.audit("tally_xml_export", detail={"from": first.isoformat(), "to": last.isoformat(), "vouchers": count})
    db.session.commit()
    name = "Nrupex-Tally-Export-%s-to-%s.zip" % (first.isoformat(), last.isoformat())
    return Response(content, mimetype="application/zip", headers={"Content-Disposition": 'attachment; filename="%s"' % name})
