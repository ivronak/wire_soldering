# Tally me "Return Requests": Store ne jo maal wapas karne ko bola (app/return_requests), accountant yahan dekhta hai.
# Enter = Credit note (sales) / Debit note (purchase) pehle se bhara hua khulta hai; Alt+X = request reject.
# Note asli me app/tally/sales.py aur app/tally/purchase.py banate hain; yahan list, reject aur prefill.
from flask import abort, jsonify, render_template, request, url_for

from app.auth import service as auth_service
from app.extensions import db
from app.models import ReturnRequest
from app.return_requests import service
from app.tally.routes import allowed, shell_config, tally_bp

NOTE_SCREEN = {"sales": "tally.credit_new", "purchase": "tally.debit_new"}
KIND_PAGE = {"sales": "sales_returns", "purchase": "purchase_returns"}


def _qty(value):
    # 5.0 -> "5", 2.5 -> "2.5", 0 -> "" (screen ke box me khaali)
    return ("%.4f" % value).rstrip("0").rstrip(".") if value else ""


def prefill(kind):
    """Credit / Debit note screen ?r=<request id> se khule to screen pehle se bhari aaye. Request Pending na ho to None."""
    request_id = request.args.get("r", type=int)
    row = db.session.get(ReturnRequest, request_id) if request_id else None
    if row is None or row.is_deleted or row.kind != kind or row.state != "Pending":
        return None
    lines = {}
    for line in row.lines:
        if kind == "sales":
            lines[line.sales_invoice_line_id] = {"qty": _qty(line.qty), "damaged": _qty(line.damaged_qty)}
        else:
            lines[line.purchase_invoice_line_id] = {"passed": _qty(line.qty), "rejected": _qty(line.rejected_qty)}
    return {"request": row.id, "no": row.request_no, "invoice": row.sales_invoice_id if kind == "sales" else row.purchase_invoice_id,
            "reason": row.reason, "lines": lines}


def waiting_for_me():
    # Jis tarah ka note user bana sakta hai, sirf wahi requests (list aur Gateway ki ginti dono isi se)
    kinds = [kind for kind, endpoint in NOTE_SCREEN.items() if allowed(endpoint)]
    return [r for r in service.pending_requests() if r.kind in kinds]


@tally_bp.route("/tally/returns")
def returns_list():
    rows = list(reversed(waiting_for_me()))      # purani request upar
    links = {r.id: url_for(NOTE_SCREEN[r.kind], r=r.id) for r in rows}
    problems = {r.id: service.problem(r) for r in rows}
    return render_template("tally_returns.html", rows=rows, links=links, problems=problems, reject_url=url_for("tally.returns_reject", request_id=0),
                           config=shell_config(back=url_for("tally.gateway")))


@tally_bp.route("/tally/returns/<int:request_id>/reject", methods=["POST"])
def returns_reject(request_id):
    row = ReturnRequest.query.filter_by(id=request_id, is_deleted=False).first_or_404()
    # Sales wali request sirf sales return ka Edit wala reject kare, purchase wali purchase return wala
    if not auth_service.user_can(auth_service.current(), KIND_PAGE[row.kind], 2):
        abort(403)
    try:
        service.close_request(row, "Rejected", request.form.get("reason"))
    except service.RequestError as error:
        db.session.rollback()
        return jsonify(success=False, error=str(error)), 400
    db.session.commit()
    return jsonify(success=True, message="Return request %s rejected." % row.request_no, redirect=url_for("tally.returns_list"))
