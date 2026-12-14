# 4.1: GSTR-3B screen (Tally jaisa). Hisaab app/accounts/gstr3b.py me; mahina aur "Mark as Filed" GSTR-1 (gst.py) jaisa.
from flask import abort, jsonify, render_template, request, url_for

from app.accounts import gstr1 as G
from app.accounts import gstr3b as B
from app.accounts.gstr1 import month_end
from app.auth import service as auth_service
from app.extensions import db
from app.models import State
from app.production_orders.scheduler import today_ist
from app.tally.gst import _error, _neighbour, _period_months, company_gst
from app.tally.reports import _ctx, _voucher_url
from app.tally.routes import allowed, tally_bp
from app.timeutil import format_ist, utc_now


def _report():
    company = company_gst()
    state = db.session.get(State, int(company["state_id"])) if company["state_id"] else None
    months = _period_months(company)
    sales = G.build(months, state.gst_state_code if state else "")
    buys = B.purchases(months)
    today = today_ist()
    date_from, date_to = month_end(months[0]).replace(day=1), month_end(months[-1])
    label = G.month_label(months[0]) if len(months) == 1 else "%s - %s" % (G.month_label(months[0]), G.month_label(months[-1]))
    filed_map = G.filed_months(B.FILED_PREFIX)
    filed = [filed_map.get(m) for m in months]
    info = {"company_gst": company, "label": label, "month": G.month_key(months[0]), "ended": date_to < today,
            "filed": all(filed), "filed_on": format_ist(filed[0][0]) if all(filed) else "", "arn": filed[0][1] if all(filed) else "",
            "gstr1_filed": all(m in sales["filed"] for m in months)}
    ctx = _ctx("GSTR-3B", date_from, date_to, today, gst=info)
    ctx["period"] = label
    return months, sales, buys, info, ctx


def _link(doc):
    voucher = G.document_voucher(doc)
    return _voucher_url(voucher) if voucher else None


@tally_bp.route("/tally/r/gstr3b")
def r_gstr3b():
    months, sales, buys, info, ctx = _report()
    out = B.outward(sales["entries"])
    taxable, nil = B.total(out["taxable"]), B.total(out["nil"])
    itc = B.total(buys["itc"])
    liability = B.total([taxable, nil])
    inward_nil = {"inter": sum(e["taxable"] for e in buys["nil"] if e["doc"]["inter"]),
                  "intra": sum(e["taxable"] for e in buys["nil"] if not e["doc"]["inter"])}
    manual_in = B.manual_input_vouchers(ctx["date_from"], ctx["date_to"])
    return render_template("tally_r_gstr3b.html", taxable=taxable, nil=nil, states=out["states"], interstate=B.total(out["interstate"]),
                           itc=itc, zero=B.total([]), inward_nil=inward_nil,
                           difference={head: liability[head] - itc[head] for head in B.HEADS + ("tax",)}, liability=liability,
                           sales_problems=len(sales["problems"]), sales_manual=len(G.manual_tax_vouchers(ctx["date_from"], ctx["date_to"])),
                           problems=len(buys["problems"]), manual=len(manual_in), manual_tax=sum(B.total([m])["tax"] for m in manual_in),
                           can_file=allowed("tally.gstr3b_filed", "POST"),
                           prev_month=_neighbour(months, -1), next_month=_neighbour(months, 1), **ctx)


SECTIONS = {
    "outward": "3.1 (a) Outward taxable supplies",
    "nil": "3.1 (c) Nil rated and exempted outward supplies",
    "interstate": "3.2 Inter-state supplies to unregistered persons",
    "itc": "4 (A) (5) All other ITC",
    "inward_nil": "5 Exempt and nil rated inward supplies",
    "problems": "Purchases that need correction (ITC not included)",
    "manual": "Accounting vouchers with Input GST (not included)",
}


@tally_bp.route("/tally/r/gstr3b/<section>")
def r_gstr3b_section(section):
    if section not in SECTIONS:
        abort(404)
    months, sales, buys, info, ctx = _report()
    rows, problems, vouchers = [], [], []
    if section in ("outward", "nil", "interstate"):
        out = B.outward(sales["entries"])
        entries = out["taxable" if section == "outward" else section]
        rows = [dict(e, href=_link(e["doc"]), no=e["doc"]["no"], kind=e["doc"]["type"]) for e in entries]
    elif section in ("itc", "inward_nil"):
        entries = buys["itc" if section == "itc" else "nil"]
        rows = [dict(e, href=_link(e["doc"]), no=e["doc"]["no"], kind=e["doc"]["kind"]) for e in entries]
    elif section == "problems":
        problems = [{"doc": doc, "why": why, "href": _link(doc)} for doc, why in buys["problems"]]
    else:
        vouchers = [dict(v, href=_voucher_url(v["voucher"])) for v in B.manual_input_vouchers(ctx["date_from"], ctx["date_to"])]
    return render_template("tally_r_gstr3b_section.html", section=section, section_name=SECTIONS[section], rows=rows,
                           total=B.total(rows), problems=problems, vouchers=vouchers, **ctx)


@tally_bp.route("/tally/r/gstr3b/filed", methods=["POST"])
def gstr3b_filed():
    # "Mark as Filed": portal par bharne ke BAAD. Isse bill nahi badalte; aage aaye purane bill agle mahine me jaate hain.
    months, sales, buys, info, ctx = _report()
    keys = [G.month_key(m) for m in months]
    back = url_for("tally.r_gstr3b", month=info["month"])
    if request.form.get("action") == "unmark":
        for month in months:
            G.set_filed(month, None, prefix=B.FILED_PREFIX)
        auth_service.audit("gstr3b.unmark", "app_settings", None, {"months": keys})
        db.session.commit()
        return jsonify(success=True, message="Filed mark removed for %s." % info["label"], redirect=back)
    if not info["company_gst"]["gstin"]:
        return _error("Fill in the company GST Details first.")
    if info["filed"]:
        return _error("%s is already marked as filed." % info["label"])
    if not info["ended"]:
        return _error("%s is not over yet, so it cannot be marked as filed." % info["label"])
    # Portal jaisa niyam: pehle GSTR-1. Warna file kiye hue 3B ke bikri wale ank baad me badal sakte the
    if not info["gstr1_filed"]:
        return _error("Mark GSTR-1 of %s as filed first." % info["label"])
    arn = (request.form.get("arn") or "").strip().upper()
    arn = "" if arn == "-" else arn
    if len(arn) > 20 or not (arn == "" or arn.isalnum()):
        return _error("The ARN can only be letters and digits, up to 20.")
    stamp = utc_now()
    for month in months:
        G.set_filed(month, stamp, arn, prefix=B.FILED_PREFIX)
    auth_service.audit("gstr3b.filed", "app_settings", None, {"months": keys, "arn": arn})
    db.session.commit()
    return jsonify(success=True, message="%s marked as filed." % info["label"], redirect=back)
