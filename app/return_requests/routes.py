# Store ka "Return requests" page (Inventory menu): maal wapas karna hai to yahan request daalo.
# Accountant ko ye Tally view -> Return Requests me dikhti hai (app/tally/returns.py), wahi Credit / Debit note banata hai.
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models import ReturnRequest
from app.production_orders.scheduler import today_ist
from app.return_requests import service

return_requests_bp = Blueprint("return_requests", __name__, template_folder="templates")

TABS = ("pending", "done", "closed")


@return_requests_bp.route("/return_requests")
def requests_list():
    tab = (request.args.get("tab") or "pending").strip().lower()
    if tab not in TABS:
        tab = "pending"
    groups = {"pending": [], "done": [], "closed": []}
    for row in service.all_requests():
        key = {"Pending": "pending", "Done": "done"}.get(row.state, "closed")
        groups[key].append(row)
    bills = {"sales": service.bill_choices("sales"), "purchase": service.bill_choices("purchase")}
    problems = {row.id: service.problem(row) for row in groups["pending"]}
    return render_template("return_requests.html", active_nav="return_requests", tab=tab, rows=groups[tab], problems=problems,
                           counts={k: len(v) for k, v in groups.items()}, bills=bills, today=today_ist().isoformat())


def _number(raw):
    raw = (raw or "").strip()
    return float(raw) if raw else 0.0


@return_requests_bp.route("/return_requests/add", methods=["POST"])
def requests_add():
    back = redirect(url_for("return_requests.requests_list"))
    kind = request.form.get("kind")
    bill_id = request.form.get("bill_id", type=int) or 0
    try:
        request_date = datetime.strptime((request.form.get("request_date") or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        flash("Enter a valid date.", "error")
        return back
    if request_date > today_ist():
        flash("The date cannot be in the future.", "error")
        return back
    wanted = {}
    try:
        # Form me har line ke do box: qty_<line id> aur extra_<line id> (sales: damaged, purchase: rejected)
        for name in request.form:
            if name.startswith("qty_"):
                line_id = int(name[4:])
                wanted[line_id] = (_number(request.form.get(name)), _number(request.form.get("extra_%d" % line_id)))
    except ValueError:
        flash("Enter valid quantities.", "error")
        return back
    try:
        row = service.create_request(kind, bill_id, request_date, request.form.get("reason"), wanted)
    except service.RequestError as error:
        db.session.rollback()
        flash(str(error), "error")
        return back
    db.session.commit()
    note = "Credit note" if row.kind == "sales" else "Debit note"
    flash("Return request %s sent to Accounts for a %s. Stock changes when the %s is made." % (row.request_no, note.lower(), note.lower()), "success")
    return back


@return_requests_bp.route("/return_requests/<int:request_id>/cancel", methods=["POST"])
def requests_cancel(request_id):
    row = ReturnRequest.query.filter_by(id=request_id, is_deleted=False).first_or_404()
    try:
        service.close_request(row, "Cancelled", request.form.get("reason"))
    except service.RequestError as error:
        db.session.rollback()
        flash(str(error), "error")
        return redirect(url_for("return_requests.requests_list"))
    db.session.commit()
    flash("Return request %s cancelled." % row.request_no, "success")
    return redirect(url_for("return_requests.requests_list", tab="closed"))
