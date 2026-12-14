# 3.1: Company ki GST detail (GSTIN, state, registration). Tally view ke GST returns (aage GSTR-1 / 3B) yahin se padhenge.
# Nayi table nahi: app_settings me key -> value. Code me koi GSTIN likha hua nahi, user screen se bharta hai.
from datetime import datetime

from flask import jsonify, render_template, request, url_for

from app.auth import service as auth_service
from app.extensions import db
from app.models import AppSetting, State
from app.tally.routes import shell_config, tally_bp
from app.validators import GSTIN_RE

REG_TYPES = ["Regular", "Composition"]
PERIODS = ["Monthly", "Quarterly"]
KEYS = {"legal_name": "company_legal_name", "gstin": "company_gstin", "state_id": "company_gst_state_id",
        "reg_type": "company_gst_reg_type", "from_date": "company_gst_from", "period": "company_gstr1_period"}


def company_gst():
    """Bhari hui GST detail (dict). Jo nahi bhari wo ''. GST reports isi ko use karein."""
    saved = {row.key: row.value or "" for row in AppSetting.query.filter(AppSetting.key.in_(list(KEYS.values()))).all()}
    return {name: saved.get(key, "") for name, key in KEYS.items()}


def _set(key, value):
    row = AppSetting.query.filter_by(key=key).first()
    if row is None:
        row = AppSetting(key=key)
        db.session.add(row)
    row.value = value


def _parse_date(text):
    for pattern in ("%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d-%m-%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            pass
    return None


def _error(message):
    return jsonify(success=False, error=message), 400


@tally_bp.route("/tally/gst/company")
def company_gst_form():
    row = company_gst()
    state = db.session.get(State, int(row["state_id"])) if row["state_id"] else None
    saved_from = _parse_date(row["from_date"]) if row["from_date"] else None
    states = State.query.filter_by(is_deleted=False, is_active=True).order_by(State.name).all()
    return render_template("tally_company_gst.html", row=row, state=state, from_text=saved_from.strftime("%d-%m-%Y") if saved_from else "",
                           states=[{"id": s.id, "label": s.name, "right": s.gst_state_code} for s in states],
                           reg_types=[{"id": t, "label": t} for t in REG_TYPES], periods=[{"id": p, "label": p} for p in PERIODS],
                           save_url=url_for("tally.company_gst_save"), config=shell_config())


@tally_bp.route("/tally/gst/company", methods=["POST"])
def company_gst_save():
    legal_name = " ".join((request.form.get("legal_name") or "").split())[:100]
    gstin = (request.form.get("gstin") or "").strip().upper()
    state_id = (request.form.get("state_id") or "").strip()
    reg_type = request.form.get("reg_type") or ""
    period = request.form.get("period") or ""
    from_text = (request.form.get("from_date") or "").strip()
    if not legal_name:
        return _error("Legal name is required.")
    state = db.session.get(State, int(state_id)) if state_id.isdigit() else None
    if state is None:
        return _error("Choose the State from the list.")
    if not GSTIN_RE.match(gstin):
        return _error("GSTIN is not valid. It must be 15 characters, like 24ABCDE1234F1Z5.")
    if gstin[:2] != state.gst_state_code:
        return _error("This GSTIN starts with %s, but the state code of %s is %s." % (gstin[:2], state.name, state.gst_state_code))
    if reg_type not in REG_TYPES or period not in PERIODS:
        return _error("Choose the Registration type and the GSTR-1 periodicity from the list.")
    from_date = _parse_date(from_text) if from_text else None
    if from_text and from_date is None:
        return _error("Write the date as DD-MM-YYYY, for example 01-07-2017.")
    values = {"legal_name": legal_name, "gstin": gstin, "state_id": str(state.id), "reg_type": reg_type,
              "from_date": from_date.isoformat() if from_date else "", "period": period}
    before = company_gst()
    for name, value in values.items():
        _set(KEYS[name], value)
    db.session.flush()
    auth_service.audit("company_gst.save", "app_settings", None, {"before": before, "after": values})
    db.session.commit()
    return jsonify(success=True, message="GST details saved.", redirect=url_for("tally.gateway"))
