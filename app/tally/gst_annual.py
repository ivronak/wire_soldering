# 4.3: GST Annual Computation screen (saal ki GST report, audit ke liye). Hisaab app/accounts/gst_annual.py me.
from datetime import date

from flask import Response, render_template, request

from app.accounts import gst_annual as A
from app.accounts.fy import fy_start_year
from app.extensions import db
from app.models import State
from app.production_orders.scheduler import today_ist
from app.tally.gst import company_gst
from app.tally.reports import _ctx
from app.tally.routes import current_period, tally_bp


def _report():
    today = today_ist()
    year = request.args.get("fy", "")
    # ?fy na ho to Alt+F2 wale period ka saal (GST 2017 se)
    start = int(year) if year.isdigit() and 2017 <= int(year) <= 2100 else fy_start_year(current_period(today)[0])
    company = company_gst()
    state = db.session.get(State, int(company["state_id"])) if company["state_id"] else None
    data = A.build(start, state.gst_state_code if state else "")
    info = {"company_gst": company, "fy": start, "label": "%d-%02d" % (start, (start + 1) % 100)}
    ctx = _ctx("GST Annual Computation", data["first"], data["last"], today, gst=info)
    return data, info, ctx


@tally_bp.route("/tally/r/gstannual")
def r_gst_annual():
    data, info, ctx = _report()
    return render_template("tally_r_gst_annual.html", d=data, **ctx)


@tally_bp.route("/tally/r/gstannual/hsn")
def r_gst_annual_hsn():
    data, info, ctx = _report()
    tables = [("HSN summary of outward supplies", A.hsn_outward(data)), ("HSN summary of inward supplies", A.hsn_inward(data))]
    tables = [(name, rows, {key: sum(r[key] for r in rows) for key in A.MONEY + ("tax",)}) for name, rows in tables]
    return render_template("tally_r_gst_annual_hsn.html", tables=tables, **ctx)


@tally_bp.route("/tally/r/gstannual/export")
def r_gst_annual_export():
    data, info, ctx = _report()
    company = info["company_gst"]
    content = A.build_excel(data, info["label"], company["gstin"], company["legal_name"])
    name = "GST_Annual_%s_%s" % (company["gstin"] or "NO-GSTIN", info["label"])
    return Response(content, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="%s.xlsx"' % name})
