# Accounts T4: Tally-style voucher entry — Contra (F4), Payment (F5), Receipt (F6), Journal (F7): Create, Alter, Cancel.
# Posting / alter / reverse ka logic purana hi hai (app/accounts/manual.py + posting.py): yahan sirf screen aur JSON save.
# Auto-posting wale voucher (invoice, receipt, bill...) yahan alter nahi hote — unka document badlega (T6). Cancel = reversal voucher (voucher no. bacha rehta hai).
# Permission: guard_map OVERRIDES me Vouchers ka Edit (GET form bhi, kyunki form kholna hi naya kaam hai).
import json
from datetime import date, datetime

from flask import abort, jsonify, render_template, request, url_for
from sqlalchemy import func

from app.accounts import billrefs, instruments, reports as rpt
from app.accounts.fy import current_fy, fy_label
from app.accounts.manual import MANUAL_SOURCE, alter_manual, delete_manual, is_cash_bank, pickable_ledgers, post_manual, reverse_manual
from app.accounts.posting import VoucherError
from app.accounts.statement import dr_cr_text
from app.auth import service as auth_service
from app.extensions import db
from app.models import Ledger, Voucher
from app.production_orders.scheduler import today_ist
from app.tally.routes import ORDER_SCREENS, VOUCHER_SCREENS, allowed, menu_items, shell_config, tally_bp

TYPES = {"contra": "Contra", "payment": "Payment", "receipt": "Receipt", "journal": "Journal"}
FKEY_OF = {"Contra": "F4", "Payment": "F5", "Receipt": "F6", "Journal": "F7"}
# Single entry: "Account" (cash / bank) ek taraf, "Particulars" doosri taraf. Particulars ki side:
PARTICULARS_SIDE = {"Payment": "Dr", "Contra": "Dr", "Receipt": "Cr"}


def _json_error(message, status=400):
    return jsonify(success=False, error=message), status


def _ledger_items():
    # Voucher me chunne layak ledger + abhi ka balance (Tally ka "Cur Bal"). Ek hi query se sab balance (paise, Dr - Cr).
    moves = rpt.movements(None, None)
    parties = billrefs.party_kind_of_ledger_id()           # customer / vendor ledger: bill-wise details yahin se khulte hain
    items = []
    for ledger in pickable_ledgers():
        net = moves.get(ledger.id, 0) / 100
        items.append({"id": ledger.id, "label": ledger.name, "group": ledger.group.name, "cashbank": is_cash_bank(ledger), "bank": instruments.is_bank(ledger), "bal": dr_cr_text(net) if net else "0.00",
                      "party": parties.get(ledger.id) if ledger.bill_by_bill else None})      # bill-by-bill "No" = popup nahi
    return items


def _next_number(vtype):
    fy = current_fy(today_ist())
    last = db.session.query(func.max(Voucher.seq)).filter(Voucher.voucher_type == vtype, Voucher.fy == fy).scalar() or 0
    return last + 1


def _shape(voucher):
    """Alter ke liye: voucher single entry (Account + Particulars) me fit hota hai? Return (mode, account_ledger_id).
    Payment / Contra: Cr side par ek hi cash / bank ledger, baaki sab Dr. Receipt: Dr side par ek hi cash / bank ledger, baaki sab Cr. Nahi to double entry."""
    vtype = voucher.voucher_type
    if vtype not in PARTICULARS_SIDE:
        return "double", None
    account_side = "Cr" if PARTICULARS_SIDE[vtype] == "Dr" else "Dr"
    account_ids = {e.ledger_id for e in voucher.entries if e.side == account_side}
    if len(account_ids) == 1:
        ledger = db.session.get(Ledger, next(iter(account_ids)))
        if is_cash_bank(ledger):
            return "single", ledger.id
    return "double", None


def _filled(vtype, voucher):
    # Kisi voucher ki lines screen me bharne layak shakal me (Alter aur Duplicate dono)
    mode, account_id = _shape(voucher)
    account_side = "Cr" if PARTICULARS_SIDE.get(vtype) == "Dr" else "Dr"
    return mode, {"narration": voucher.narration or "", "account": account_id,
                  "lines": [{"ledger": e.ledger_id, "side": e.side, "amount": "%.2f" % e.amount} for e in voucher.entries
                            if mode == "double" or not (e.ledger_id == account_id and e.side == account_side)]}


def _form(vtype, voucher=None, mode=None, copy=None):
    """voucher = Alter. copy = Duplicate (Alt+2): wahi lines, aaj ki date, naya number; bill-wise refs copy nahi hote."""
    items = _ledger_items()
    data = {"type": vtype, "alter": voucher.id if voucher else None, "copy": copy.id if copy else None, "ledgers": items, "today": today_ist().isoformat(),
            "particularsSide": PARTICULARS_SIDE.get(vtype), "number": voucher.seq if voucher else _next_number(vtype)}
    if voucher is not None:
        mode, filled = _filled(vtype, voucher)
        data.update(filled, date=voucher.voucher_date.isoformat())
        data["voucherNo"] = voucher.voucher_no
        data["refs"] = billrefs.refs_for_form(voucher)
        data["cheque"] = instruments.for_form(voucher)
        back = url_for("tally.r_daybook")
    elif copy is not None:
        mode, filled = _filled(vtype, copy)
        data.update(filled, date=today_ist().isoformat())
        back = url_for("tally.r_daybook")
    else:
        mode = "double" if vtype == "Journal" else (mode if mode in ("single", "double") else "single")
        # 7.3 Alt+I (Day Book): naya voucher chuni hui line ki date par. Galat ya aage ki date = aaj
        try:
            on = datetime.strptime(request.args.get("date", ""), "%Y-%m-%d").date()
        except ValueError:
            on = today_ist()
        data.update({"date": min(on, today_ist()).isoformat(), "narration": "", "account": None, "lines": []})
        back = url_for("tally.gateway")
    data.setdefault("cheque", {"no": "", "date": ""})       # 7.6: Duplicate / naya voucher me cheque khaali
    data["mode"] = mode
    data["urls"] = {"bills": url_for("tally.voucher_bills"), "narration": url_for("tally.voucher_narration"), "save": url_for("tally.voucher_alter_save", voucher_id=voucher.id) if voucher else url_for("tally.voucher_create", vslug=vtype.lower()),
                    "cancel": url_for("tally.voucher_cancel", voucher_id=voucher.id) if voucher else None,
                    "duplicate": url_for("tally.voucher_new", vslug=vtype.lower(), copy=voucher.id) if voucher else None,
                    "delete": url_for("tally.voucher_delete", voucher_id=voucher.id) if voucher else None,
                    "newLedger": url_for("tally.ledger_new", popup=1) if allowed("tally.ledger_create", "POST") else None,
                    "toggle": None if (voucher or copy or vtype == "Journal") else url_for("tally.voucher_new", vslug=vtype.lower(), mode="single" if mode == "double" else "double")}
    return render_template("tally_voucher.html", v=data, vtype=vtype, alter=voucher is not None, config=shell_config(back=back))


@tally_bp.route("/tally/vouchers")
def voucher_menu():
    # 7.1: accounting ke saath Sales / Purchase / Credit / Debit bhi yahin (Invoices wale user ke paas Vouchers ki permission na bhi ho)
    items = [("%s  (%s)" % (name, FKEY_OF[name]), url_for("tally.voucher_new", vslug=slug), name[0])
             for slug, name in TYPES.items() if allowed("tally.voucher_new")]
    # 7.3: F10 = saare voucher type, isliye order / delivery / receipt bhi (ye ERP ke page kholte hain)
    for group in (menu_items(VOUCHER_SCREENS), menu_items(ORDER_SCREENS)):
        if items and group:
            items.append(("gap",))
        items += group
    return render_template("tally_menu.html", title="Vouchers", items=items, back=url_for("tally.gateway"), config=shell_config())


@tally_bp.route("/tally/voucher/<vslug>/new")
def voucher_new(vslug):
    vtype = TYPES.get(vslug)
    if vtype is None:
        return voucher_menu()
    copy = db.session.get(Voucher, request.args.get("copy", type=int) or 0)
    # Sirf hath ka banaya, usi type ka voucher duplicate hota hai (bill / invoice wale apne document se bante hain)
    if copy is not None and (copy.source_type != MANUAL_SOURCE or copy.voucher_type != vtype or copy.reverses_voucher_id or copy.status == "Deleted"):
        copy = None
    return _form(vtype, mode=request.args.get("mode"), copy=copy)


@tally_bp.route("/tally/voucher/<int:voucher_id>/alter")
def voucher_alter(voucher_id):
    voucher = db.get_or_404(Voucher, voucher_id)
    if voucher.status == "Deleted":
        abort(404)
    if voucher.source_type != MANUAL_SOURCE or voucher.voucher_type not in TYPES.values():
        return render_template("tally_menu.html", title="Voucher cannot be altered here", items=[("Back to Day Book", url_for("tally.r_daybook"))],
                               back=url_for("tally.r_daybook"), config=shell_config(back=url_for("tally.r_daybook"))), 400
    return _form(voucher.voucher_type, voucher=voucher)


def _read_payload():
    """Form se (date, lines, narration). Galat ho to VoucherError."""
    try:
        vdate = datetime.strptime((request.form.get("date") or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        raise VoucherError("Enter a valid voucher date.")
    if vdate > today_ist():
        raise VoucherError("The voucher date cannot be in the future.")
    try:
        raw = json.loads(request.form.get("lines") or "[]")
    except ValueError:
        raise VoucherError("The voucher lines could not be read.")
    lines = []
    for row in raw:
        ledger = db.session.get(Ledger, int(row.get("ledger") or 0))
        if ledger is None or row.get("side") not in ("Dr", "Cr"):
            raise VoucherError("Each line needs a ledger.")
        try:
            amount = float(row.get("amount"))
        except (TypeError, ValueError):
            raise VoucherError("Enter valid amounts.")
        lines.append((ledger, row["side"], amount))
    try:
        refs = json.loads(request.form.get("refs") or "[]")
    except ValueError:
        raise VoucherError("The bill-wise details could not be read.")
    return vdate, lines, (request.form.get("narration") or "").strip()[:255] or None, refs


def _save_cheque(voucher):
    # 7.6: Account (bank) ke saath cheque no. / date. chq_on = 1 sirf single entry screen bhejti hai; double entry me purana cheque jaisa tha waisa
    if request.form.get("chq_on") != "1":
        return
    raw = (request.form.get("chq_date") or "").strip()
    try:
        cheque_date = datetime.strptime(raw, "%Y-%m-%d").date() if raw else None
    except ValueError:
        raise VoucherError("Enter a valid cheque date.")
    instruments.save(voucher, request.form.get("chq_bank", type=int), request.form.get("chq_no"), cheque_date)


@tally_bp.route("/tally/voucher/bills")
def voucher_bills():
    # Bill-wise details ke liye: party ledger ke baaki bills (JSON). voucher = alter ke waqt us voucher ke apne refs wapas baaki me gine jaate hain
    ledger = db.session.get(Ledger, request.args.get("ledger", type=int) or 0)
    voucher = db.session.get(Voucher, request.args.get("voucher", type=int) or 0)
    if ledger is None:
        return _json_error("Ledger not found.", 404)
    return jsonify(success=True, bills=billrefs.open_items(ledger, voucher))


@tally_bp.route("/tally/voucher/narration")
def voucher_narration():
    # 7.3 Alt+R: is ledger wale pichhle (hath se bane) voucher ka narration. voucher = Alter me khud wala voucher chhodne ke liye
    ledger_id = request.args.get("ledger", type=int) or 0
    last = (Voucher.query.filter(Voucher.source_type == MANUAL_SOURCE, Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None),
                                 Voucher.narration.isnot(None), Voucher.narration != "", Voucher.id != (request.args.get("voucher", type=int) or 0),
                                 Voucher.entries.any(ledger_id=ledger_id))
            .order_by(Voucher.voucher_date.desc(), Voucher.id.desc()).first())
    return jsonify(success=True, narration=last.narration if last else "")


@tally_bp.route("/tally/voucher/<vslug>/new", methods=["POST"])
def voucher_create(vslug):
    vtype = TYPES.get(vslug)
    if vtype is None:
        return _json_error("Unknown voucher type.", 404)
    try:
        vdate, lines, narration, refs = _read_payload()
        voucher = post_manual(vtype, vdate, lines, narration, created_by_id=auth_service.actor_id())
        billrefs.save_refs(voucher, refs)
        _save_cheque(voucher)
        db.session.commit()
    except VoucherError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="%s voucher %s saved." % (vtype, voucher.voucher_no),
                   redirect=url_for("tally.voucher_new", vslug=vslug, mode=request.form.get("mode") or "single"))


@tally_bp.route("/tally/voucher/<int:voucher_id>/alter", methods=["POST"])
def voucher_alter_save(voucher_id):
    voucher = db.get_or_404(Voucher, voucher_id)
    try:
        vdate, lines, narration, refs = _read_payload()
        alter_manual(voucher, vdate, lines, narration, by_id=auth_service.actor_id())
        billrefs.save_refs(voucher, refs)
        _save_cheque(voucher)
        db.session.commit()
    except VoucherError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Voucher %s altered. Edit log updated." % voucher.voucher_no, redirect=url_for("tally.r_daybook"))


@tally_bp.route("/tally/voucher/<int:voucher_id>/cancel", methods=["POST"])
def voucher_cancel(voucher_id):
    # Tally ka Cancel: voucher number bacha rehta hai, ulta (reversal) voucher banta hai, reason zaroori
    voucher = db.get_or_404(Voucher, voucher_id)
    try:
        reversal = reverse_manual(voucher, request.form.get("reason"), created_by_id=auth_service.actor_id())
        db.session.commit()
    except VoucherError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Voucher %s cancelled (reversal %s)." % (voucher.voucher_no, reversal.voucher_no), redirect=url_for("tally.r_daybook"))


@tally_bp.route("/tally/voucher/<int:voucher_id>/delete", methods=["POST"])
def voucher_delete(voucher_id):
    # Tally ka Delete (Alt+D): voucher har jagah se hat jaata hai; database me record rehta hai
    voucher = db.get_or_404(Voucher, voucher_id)
    try:
        delete_manual(voucher, by_id=auth_service.actor_id())
        auth_service.audit("voucher.delete", "voucher", voucher.id, {"no": voucher.voucher_no})
        db.session.commit()
    except VoucherError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message="Voucher %s deleted." % voucher.voucher_no, redirect=url_for("tally.r_daybook"))
