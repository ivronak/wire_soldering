# 3.1: Company ki GST detail (GSTIN, state, registration). Tally view ke GST returns (aage GSTR-1 / 3B) yahin se padhenge.
# Nayi table nahi: app_settings me key -> value. Code me koi GSTIN likha hua nahi, user screen se bharta hai.
import json
from datetime import date, datetime

from flask import Response, abort, jsonify, render_template, request, url_for

from app.accounts import gst_rates as R
from app.accounts import gstr1 as G
from app.accounts import gstr1_export as X
from app.accounts import hsn as H
from app.auth import service as auth_service
from app.extensions import db
from app.models import AppSetting, GstRateChange, HsnRate, Product, State, TaxRate
from app.production_orders.scheduler import today_ist
from app.tally.reports import _ctx, _voucher_url
from app.tally.routes import allowed, saved_period, shell_config, tally_bp
from app.timeutil import format_ist, utc_now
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


# ---------------- 3.6: GST rate "is tareekh se lagu" (Tally me stock item ki GST Rate history) ----------------

def _day_text(day):
    return "From the beginning" if day == R.BASE_DATE else day.strftime("%d-%m-%Y")


def _percent(tax_rate):
    return ("%g%%" % tax_rate.rate_percent) if tax_rate else ""


@tally_bp.route("/tally/gst/rates")
def gst_rates_list():
    today = today_ist()
    rows = []
    for product in Product.query.filter_by(is_deleted=False, is_active=True).order_by(Product.name).all():
        dated = R.changes(product.id)
        coming = next((c for c in dated if c.applicable_from > today), None)
        rows.append({"product": product, "now": _percent(R.rate_for(product, today)),
                     "next": "%s from %s" % (_percent(coming.tax_rate), _day_text(coming.applicable_from)) if coming else ""})
    return render_template("tally_gst_rates.html", rows=rows, config=shell_config(back=url_for("tally.gateway")))


def _product(product_id):
    product = db.session.get(Product, product_id)
    if product is None or product.is_deleted:
        abort(404)
    return product


@tally_bp.route("/tally/gst/rates/<int:product_id>")
def gst_rates_item(product_id):
    product = _product(product_id)
    today = today_ist()
    dated = R.changes(product.id)
    active = R._on(dated, today) if dated else None
    history = [{"id": c.id, "from": _day_text(c.applicable_from), "rate": _percent(c.tax_rate), "slab": c.tax_rate.code,
                "note": "Applies today" if active is c else ("Coming" if c.applicable_from > today else ""),
                "removable": c.applicable_from != R.BASE_DATE} for c in dated]
    rates = TaxRate.query.filter_by(is_deleted=False, is_active=True).order_by(TaxRate.rate_percent, TaxRate.code).all()
    return render_template("tally_gst_rate_item.html", product=product, history=history, now=_percent(R.rate_for(product, today)),
                           can_edit=allowed("tally.gst_rate_save", "POST"),
                           rates=[{"id": t.id, "label": "%s - %s" % (_percent(t), t.label), "right": t.code} for t in rates],
                           save_url=url_for("tally.gst_rate_save", product_id=product.id),
                           config=shell_config(back=url_for("tally.gst_rates_list")))


@tally_bp.route("/tally/gst/rates/<int:product_id>", methods=["POST"])
def gst_rate_save(product_id):
    product = _product(product_id)
    from_text = (request.form.get("applicable_from") or "").strip()
    day = _parse_date(from_text)
    if day is None:
        return _error("Write the date as DD-MM-YYYY, for example 01-04-2027.")
    if day <= R.BASE_DATE:
        return _error("The date must be after 01-07-2017, when GST started.")
    raw = request.form.get("tax_rate_id") or ""
    rate = db.session.get(TaxRate, int(raw)) if raw.isdigit() else None
    if rate is None or rate.is_deleted or not rate.is_active:
        return _error("Choose the GST rate from the list.")
    current = R.rate_for(product, day)
    if current is not None and current.id == rate.id:
        return _error("The rate on that date is already %s." % _percent(rate))
    change = R.set_change(product, day, rate)
    kept = R.bills_on_or_after(product.id, day, rate.id)
    auth_service.audit("gst_rate.save", "gst_rate_change", change.id, {"product": product.code, "from": day.isoformat(), "rate": rate.rate_percent})
    db.session.commit()
    message = "%s from %s saved for %s." % (_percent(rate), day.strftime("%d-%m-%Y"), product.name)
    if kept:
        message += " %d bill(s) dated on or after it keep their old rate." % kept
    return jsonify(success=True, message=message, redirect=url_for("tally.gst_rates_item", product_id=product.id))


@tally_bp.route("/tally/gst/rates/change/<int:change_id>/remove", methods=["POST"])
def gst_rate_remove(change_id):
    change = db.session.get(GstRateChange, change_id)
    if change is None or change.is_deleted:
        abort(404)
    if change.applicable_from == R.BASE_DATE:
        return _error("The starting rate cannot be removed. Remove the later changes instead.")
    auth_service.audit("gst_rate.remove", "gst_rate_change", change.id,
                       {"product": change.product.code, "from": change.applicable_from.isoformat(), "rate": change.tax_rate.rate_percent})
    R.remove_change(change)
    db.session.commit()
    return jsonify(success=True, message="Rate change removed. Bills already made are not changed.",
                   redirect=url_for("tally.gst_rates_item", product_id=change.product_id))


# ---------------- 3.7: HSN code -> GST rate ki list ----------------

def _rate_choices():
    rates = TaxRate.query.filter_by(is_deleted=False, is_active=True).order_by(TaxRate.rate_percent, TaxRate.code).all()
    return [{"id": t.id, "label": "%s - %s" % (_percent(t), t.label), "right": t.code} for t in rates]


def _hsn_items():
    """Har item ke saath uski list wali line (by HSN). Return: (entries, {entry id: [item, ...]}, list me na mile item)."""
    entries = H.entries()
    by_code = {entry.hsn_code: entry for entry in entries}
    under, outside = {entry.id: [] for entry in entries}, []
    for item in H.items():
        entry = H.match(item["hsn"], by_code)
        item["percent"] = _percent(item["rate"])
        if entry is None:
            outside.append(item)
        else:
            item["differs"] = item["rate"] is None or item["rate"].rate_percent != entry.tax_rate.rate_percent
            under[entry.id].append(item)
    return entries, under, outside


@tally_bp.route("/tally/gst/hsn")
def hsn_list():
    entries, under, outside = _hsn_items()
    rows = [{"entry": e, "rate": _percent(e.tax_rate), "items": len(under[e.id]), "differs": sum(1 for i in under[e.id] if i["differs"])} for e in entries]
    missing = {}
    for item in outside:
        row = missing.setdefault(item["hsn"], {"hsn": item["hsn"], "items": 0, "rates": []})
        row["items"] += 1
        if item["percent"] and item["percent"] not in row["rates"]:
            row["rates"].append(item["percent"])
    return render_template("tally_hsn.html", rows=rows, missing=[missing[code] for code in sorted(missing)],
                           can_edit=allowed("tally.hsn_create", "POST"), config=shell_config(back=url_for("tally.gateway")))


def _hsn_form(entry, code="", items=()):
    save_url = url_for("tally.hsn_update", entry_id=entry.id) if entry else url_for("tally.hsn_create")
    return render_template("tally_hsn_item.html", entry=entry, code=entry.hsn_code if entry else code, items=items,
                           rate_name="%s - %s" % (_percent(entry.tax_rate), entry.tax_rate.label) if entry else "",
                           rates=_rate_choices(), save_url=save_url,
                           can_edit=allowed("tally.hsn_create", "POST"), config=shell_config(back=url_for("tally.hsn_list")))


def _hsn_entry(entry_id):
    entry = db.session.get(HsnRate, entry_id)
    if entry is None or entry.is_deleted:
        abort(404)
    return entry


@tally_bp.route("/tally/gst/hsn/new")
def hsn_new():
    return _hsn_form(None, code=H.normal(request.args.get("code"))[:8])


@tally_bp.route("/tally/gst/hsn/<int:entry_id>")
def hsn_item(entry_id):
    entry = _hsn_entry(entry_id)
    entries, under, outside = _hsn_items()
    return _hsn_form(entry, items=under[entry.id])


def _hsn_save(entry):
    code = H.normal(request.form.get("hsn_code"))
    if not H.valid(code):
        return _error("The HSN code must be 4, 6 or 8 digits.")
    description = " ".join((request.form.get("description") or "").split())[:100]
    raw = request.form.get("tax_rate_id") or ""
    rate = db.session.get(TaxRate, int(raw)) if raw.isdigit() else None
    if not H.usable(rate):
        return _error("Choose the GST rate from the list.")
    twin = HsnRate.query.filter_by(hsn_code=code, is_deleted=False).first()
    if twin is not None and (entry is None or twin.id != entry.id):
        return _error("HSN %s is already in the list." % code)
    before = None
    if entry is None:
        entry = HsnRate()
        db.session.add(entry)
    else:
        before = {"hsn": entry.hsn_code, "rate": entry.tax_rate.rate_percent}
    entry.hsn_code, entry.description, entry.tax_rate_id = code, description, rate.id
    db.session.flush()
    auth_service.audit("hsn_rate.save", "hsn_rate", entry.id, {"before": before, "after": {"hsn": code, "rate": rate.rate_percent}})
    db.session.commit()
    entries, under, outside = _hsn_items()
    differs = sum(1 for i in under[entry.id] if i["differs"])
    message = "HSN %s saved at %s." % (code, _percent(rate))
    if differs:
        message += " %d item(s) under it have another rate. They are not changed." % differs
    return jsonify(success=True, message=message, redirect=url_for("tally.hsn_list"))


@tally_bp.route("/tally/gst/hsn/new", methods=["POST"])
def hsn_create():
    return _hsn_save(None)


@tally_bp.route("/tally/gst/hsn/<int:entry_id>", methods=["POST"])
def hsn_update(entry_id):
    return _hsn_save(_hsn_entry(entry_id))


@tally_bp.route("/tally/gst/hsn/<int:entry_id>/remove", methods=["POST"])
def hsn_remove(entry_id):
    entry = _hsn_entry(entry_id)
    entry.is_deleted = True
    auth_service.audit("hsn_rate.remove", "hsn_rate", entry.id, {"hsn": entry.hsn_code, "rate": entry.tax_rate.rate_percent})
    db.session.commit()
    return jsonify(success=True, message="HSN %s removed from the list. Items and bills are not changed." % entry.hsn_code,
                   redirect=url_for("tally.hsn_list"))


# ---------------- 3.2: GSTR-1 report ----------------

def _period_months(company):
    # ?month=YYYY-MM (na ho to chalu mahina). Quarterly wali company ke liye us mahine ka poora quarter (Apr-Jun, Jul-Sep...)
    today = today_ist()
    try:
        picked = datetime.strptime(request.args.get("month") or request.form.get("month") or "", "%Y-%m").date()
    except ValueError:
        # Alt+F2 se purana saal chuna ho to us period ka aakhri mahina; aaj period ke andar ho to chalu mahina
        saved = saved_period()
        picked = min(max(today, saved[0]), saved[1]) if saved else today
    if company["period"] == "Quarterly":
        first = picked.month - (picked.month - 1) % 3
        return [(picked.year, first + i) for i in range(3)]
    return [(picked.year, picked.month)]


def _report():
    company = company_gst()
    state = db.session.get(State, int(company["state_id"])) if company["state_id"] else None
    months = _period_months(company)
    data = G.build(months, state.gst_state_code if state else "")
    today = today_ist()
    date_from, date_to = date(months[0][0], months[0][1], 1), G.month_end(months[-1])
    label = G.month_label(months[0]) if len(months) == 1 else "%s - %s" % (G.month_label(months[0]), G.month_label(months[-1]))
    filed = [data["filed"].get(m) for m in months]
    info = {"company_gst": company, "label": label, "month": G.month_key(months[0]), "ended": date_to < today,
            "filed": all(filed), "filed_on": format_ist(filed[0][0]) if all(filed) else "", "arn": filed[0][1] if all(filed) else ""}
    ctx = _ctx("GSTR-1", date_from, date_to, today, gst=info)
    ctx["period"] = label
    return months, data, info, ctx


def _neighbour(months, step):
    index = months[0][0] * 12 + months[0][1] - 1 + step * len(months)
    return "%04d-%02d" % (index // 12, index % 12 + 1)


@tally_bp.route("/tally/r/gstr1")
def r_gstr1():
    months, data, info, ctx = _report()
    entries = data["entries"]
    rows = [{"key": key, "name": name, **G.totals([e for e in entries if e["section"] == key])} for key, name in G.SECTIONS]
    return render_template("tally_r_gstr1.html", rows=rows, total=G.totals(entries), problems=len(data["problems"]),
                           bad_hsn=sum(1 for r in G.hsn_summary(entries) if not r["hsn_ok"]),
                           json_blocked=X.blockers(data, info["company_gst"]["gstin"]), amended=len(X.amendments(data)),
                           manual=len(G.manual_tax_vouchers(ctx["date_from"], ctx["date_to"])), can_file=allowed("tally.gstr1_filed", "POST"),
                           prev_month=_neighbour(months, -1), next_month=_neighbour(months, 1), **ctx)


def _link(doc):
    voucher = G.document_voucher(doc)
    return _voucher_url(voucher) if voucher else None


@tally_bp.route("/tally/r/gstr1/hsn")
def r_gstr1_hsn():
    # 3.3: HSN Summary (Table 12). ?to=b2b&hsn=..&uqc=..&rate=.. ho to us line ke bill
    months, data, info, ctx = _report()
    rows = G.hsn_summary(data["entries"])
    pick = tuple(request.args.get(name) for name in ("to", "hsn", "uqc", "rate"))
    row, docs = None, []
    if pick[0]:
        row = next((r for r in rows if (r["kind"], r["hsn"], r["uqc"], "%g" % r["rate"]) == pick), None)
        if row is None:
            abort(404)
        docs = [dict(d, href=_link(d["entry"]["doc"])) for d in row["docs"]]
    tables = []
    for kind, name in (("b2b", "B2B Supplies"), ("b2c", "B2C Supplies")):
        mine = [r for r in rows if r["kind"] == kind]
        tables.append({"name": name, "rows": mine, "total": {key: sum(r[key] for r in mine) for key in G.AMOUNT_KEYS}})
    return render_template("tally_r_gstr1_hsn.html", tables=tables, row=row, docs=docs, total=G.totals(data["entries"]), **ctx)


@tally_bp.route("/tally/r/gstr1/export/<kind>")
def r_gstr1_export(kind):
    # 3.5: JSON (portal) ya Excel (CA) download. JSON tabhi banta hai jab rukawat na ho.
    if kind not in ("json", "excel"):
        abort(404)
    months, data, info, ctx = _report()
    company = info["company_gst"]
    name = "GSTR1_%s_%s" % (company["gstin"] or "NO-GSTIN", info["month"])
    if kind == "excel":
        content = X.build_excel(data, months, info["label"], company["gstin"], company["legal_name"])
        return Response(content, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="%s.xlsx"' % name})
    blocked = X.blockers(data, company["gstin"])
    if blocked:
        return Response("The JSON file was not made. " + " ".join(blocked), 400, mimetype="text/plain")
    return Response(json.dumps(X.build_json(data, months, company["gstin"]), indent=1), mimetype="application/json",
                    headers={"Content-Disposition": 'attachment; filename="%s.json"' % name})


@tally_bp.route("/tally/r/gstr1/documents")
def r_gstr1_documents():
    # 3.4: Document Summary (Table 13). ?series=INV-2026 ho to us series ke saare number
    months, data, info, ctx = _report()
    rows = G.document_summary(months)
    row, docs = None, []
    if request.args.get("series"):
        row = next((r for r in rows if r["series"] == request.args["series"]), None)
        if row is None:
            abort(404)
        docs = [dict(d, href=_link(d)) for d in row["docs"]]
    return render_template("tally_r_gstr1_docs.html", rows=rows, row=row, docs=docs, **ctx)


@tally_bp.route("/tally/r/gstr1/<section>")
def r_gstr1_section(section):
    names = dict(G.SECTIONS, problems="Needs correction (not included)", manual="Accounting vouchers with Output GST (not included)")
    if section not in names:
        abort(404)
    months, data, info, ctx = _report()

    entries = [e for e in data["entries"] if e["section"] == section]
    rows = [dict(e, href=_link(e["doc"])) for e in entries]
    problems = [{"doc": doc, "why": why, "href": _link(doc)} for doc, why in data["problems"]] if section == "problems" else []
    vouchers = [{"voucher": v, "href": _voucher_url(v)} for v in G.manual_tax_vouchers(ctx["date_from"], ctx["date_to"])] if section == "manual" else []
    return render_template("tally_r_gstr1_section.html", section=section, section_name=names[section], rows=rows, total=G.totals(entries),
                           by_rate=G.rate_wise(entries) if section.startswith("b2cs") else [], problems=problems, vouchers=vouchers, **ctx)


@tally_bp.route("/tally/r/gstr1/filed", methods=["POST"])
def gstr1_filed():
    # "Mark as Filed": portal par bharne ke BAAD lagate hain. Isse bill nahi badalte; sirf aage ke badlav amendment me dikhte hain.
    months, data, info, ctx = _report()
    keys = [G.month_key(m) for m in months]
    back = url_for("tally.r_gstr1", month=info["month"])
    if request.form.get("action") == "unmark":
        for month in months:
            G.set_filed(month, None)
        auth_service.audit("gstr1.unmark", "app_settings", None, {"months": keys})
        db.session.commit()
        return jsonify(success=True, message="Filed mark removed for %s." % info["label"], redirect=back)
    if not info["company_gst"]["gstin"]:
        return _error("Fill in the company GST Details first.")
    if info["filed"]:
        return _error("%s is already marked as filed." % info["label"])
    if not info["ended"]:
        return _error("%s is not over yet, so it cannot be marked as filed." % info["label"])
    if any(doc["posted_at"] is not None for doc, _why in data["problems"]):
        return _error("Correct the vouchers listed under Needs correction first.")
    arn = (request.form.get("arn") or "").strip().upper()
    arn = "" if arn == "-" else arn
    if len(arn) > 20 or not (arn == "" or arn.isalnum()):
        return _error("The ARN can only be letters and digits, up to 20.")
    stamp = utc_now()
    for month in months:
        G.set_filed(month, stamp, arn)
    auth_service.audit("gstr1.filed", "app_settings", None, {"months": keys, "arn": arn})
    db.session.commit()
    return jsonify(success=True, message="%s marked as filed." % info["label"], redirect=back)
