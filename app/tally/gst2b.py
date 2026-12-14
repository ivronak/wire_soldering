# 4.2: GSTR-2B Reconciliation screen: portal ki file upload, aur Books vs 2B. Hisaab app/accounts/gstr2b.py me.
from flask import abort, jsonify, render_template, request, url_for

from app.accounts import gstr1 as G
from app.accounts import gstr2b as R
from app.accounts import gstr3b as B
from app.auth import service as auth_service
from app.extensions import db
from app.models import Gstr2bFile
from app.production_orders.scheduler import today_ist
from app.tally.gst import _error, _neighbour, _period_months, company_gst
from app.tally.reports import _ctx, _voucher_url
from app.tally.routes import allowed, tally_bp
from app.timeutil import format_ist

STATUSES = [("matched", "Matched"), ("mismatch", "Mismatch"), ("books", "In books, not in 2B"),
            ("portal", "In 2B, not in books"), ("noitc", "ITC not available as per 2B")]


def _report():
    company = company_gst()
    months = _period_months(company)
    data = R.month_rows(months)
    today = today_ist()
    date_from, date_to = G.month_end(months[0]).replace(day=1), G.month_end(months[-1])
    label = G.month_label(months[0]) if len(months) == 1 else "%s - %s" % (G.month_label(months[0]), G.month_label(months[-1]))
    info = {"company_gst": company, "label": label, "month": G.month_key(months[0]),
            "missing": ", ".join(G.month_label(m) for m in data["missing"])}
    ctx = _ctx("GSTR-2B Reconciliation", date_from, date_to, today, gst=info)
    ctx["period"] = label
    return months, data, info, ctx


@tally_bp.route("/tally/r/gstr2b")
def r_gstr2b():
    months, data, info, ctx = _report()
    rows = data["rows"]
    lines = [{"key": key, "name": name, **R.total([r for r in rows if r["status"] == key])} for key, name in STATUSES]
    # Client ki asli zaroorat: kis supplier ki credit nahi aayi
    suppliers = {}
    for row in rows:
        if row["status"] == "books" and row["book"]["kind"] != "Debit note":      # debit note par credit "aani" nahi hoti
            line = suppliers.setdefault(row["book"]["gstin"], {"name": row["book"]["party"], "gstin": row["book"]["gstin"], "count": 0, "tax": 0})
            line["count"] += 1
            line["tax"] += row["money"]["tax"]
    portal_itc = sum(r["money"]["tax"] for r in rows if r["portal"] is not None and r["status"] != "noitc")
    uploaded = [{"item": item, "month": G.month_label((item.period.year, item.period.month)), "on": format_ist(item.created_at),
                 "by": item.uploaded_by.full_name if item.uploaded_by else "", "count": len(item.docs)} for item in data["files"]]
    return render_template("tally_r_gstr2b.html", lines=lines, suppliers=sorted(suppliers.values(), key=lambda s: -s["tax"]),
                           portal_itc=portal_itc, books_itc=B.total(B.purchases(months)["itc"])["tax"], uploaded=uploaded,
                           other=sum(item.other_count for item in data["files"]), can_upload=allowed("tally.gstr2b_upload", "POST"),
                           prev_month=_neighbour(months, -1), next_month=_neighbour(months, 1), **ctx)


@tally_bp.route("/tally/r/gstr2b/<status>")
def r_gstr2b_rows(status):
    names = dict(STATUSES)
    if status not in names:
        abort(404)
    months, data, info, ctx = _report()
    rows = [r for r in data["rows"] if r["status"] == status]
    for row in rows:
        voucher = G.document_voucher(row["book"]) if row["book"] else None
        row["href"] = _voucher_url(voucher) if voucher else None
        row["day"] = row["portal"]["day"] if row["portal"] else row["book"]["date"]
    rows.sort(key=lambda r: (r["day"], (r["portal"] or r["book"])["gstin"]))
    return render_template("tally_r_gstr2b_rows.html", section_name=names[status], status=status, rows=rows, total=R.total(rows), **ctx)


@tally_bp.route("/tally/r/gstr2b/upload", methods=["POST"])
def gstr2b_upload():
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return _error("Choose the GSTR-2B file.")
    gstin = company_gst()["gstin"]
    if not gstin:
        return _error("Fill in the company GST Details first.")
    try:
        data = R.parse(upload.read())
    except R.FileError as error:
        return _error(str(error))
    if data["gstin"] != gstin:
        return _error("This file is for GSTIN %s, not for %s." % (data["gstin"] or "(none)", gstin))
    old = Gstr2bFile.query.filter_by(period=data["period"], is_deleted=False).all()
    for row in old:
        row.is_deleted = True
    name = upload.filename.replace("\\", "/").split("/")[-1][:120]
    item = Gstr2bFile(period=data["period"], file_name=name, docs=data["docs"], other_count=data["other"],
                      uploaded_by_id=auth_service.actor_id())
    db.session.add(item)
    db.session.flush()
    month = (data["period"].year, data["period"].month)
    auth_service.audit("gstr2b.upload", "gstr2b_file", item.id, {"month": G.month_key(month), "file": name, "documents": len(data["docs"])})
    db.session.commit()
    message = "%s: %d document(s) read%s." % (G.month_label(month), len(data["docs"]), ", the earlier file is replaced" if old else "")
    return jsonify(success=True, message=message, redirect=url_for("tally.r_gstr2b", month=G.month_key(month)))


@tally_bp.route("/tally/r/gstr2b/file/<int:file_id>/remove", methods=["POST"])
def gstr2b_remove(file_id):
    item = db.session.get(Gstr2bFile, file_id)
    if item is None or item.is_deleted:
        abort(404)
    item.is_deleted = True
    month = (item.period.year, item.period.month)
    auth_service.audit("gstr2b.remove", "gstr2b_file", item.id, {"month": G.month_key(month), "file": item.file_name})
    db.session.commit()
    return jsonify(success=True, message="GSTR-2B file of %s removed." % G.month_label(month),
                   redirect=url_for("tally.r_gstr2b", month=G.month_key(month)))
