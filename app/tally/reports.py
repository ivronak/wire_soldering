# Accounts T5: Tally-style reports — Day Book, Trial Balance, Group Summary, Ledger Vouchers, Profit & Loss A/c, Balance Sheet.
# Drill-down: Trial Balance / Balance Sheet / P&L -> Group Summary -> Ledger Vouchers -> Voucher (Alter). Esc = pichhli report (browser history).
# F2 = period badlo (URL ?from=&to=, drill-down links me bhi saath jaata hai). Hisaab app/accounts/tally_reports.py me. Permission: Accounts reports View.
from datetime import date, datetime
from itertools import zip_longest

from flask import abort, jsonify, render_template, request, url_for

from app.accounts import instruments as INS
from app.accounts import tally_reports as TR
from app.accounts.billrefs import party_of
from app.accounts.fy import current_fy, fy_bounds
from app.accounts.posting import VOUCHER_TYPES
from app.extensions import db
from app.models import ChartOfAccountsGroup, Ledger, SalesInvoice, SalesVoucherType, Voucher
from app.production_orders.scheduler import today_ist
from app.tally import share as SH
from app.tally import verify as VER
from app.tally.routes import COMPANY, allowed, current_period, shell_config, tally_bp


def _iso(name, default):
    try:
        return datetime.strptime((request.args.get(name) or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return default


def _period():
    today = today_ist()
    start, end = current_period(today)                                  # Alt+F2 wala period (5.2)
    date_from, date_to = _iso("from", start), _iso("to", end)           # URL ka from / to = F2, sirf is report ke liye
    if date_from > date_to:
        date_from = date_to
    return today, date_from, date_to


def _fmt(d):
    return "%d-%s-%s" % (d.day, d.strftime("%b"), d.strftime("%y"))


def _ctx(title, date_from, date_to, today, single=False, **extra):
    period = ("As on " + _fmt(date_to)) if single else ("%s to %s" % (_fmt(date_from), _fmt(date_to)))
    q = {"from": date_from.isoformat(), "to": date_to.isoformat()}
    return dict(rtitle=title, company=COMPANY, period=period, single=single, date_from=date_from, date_to=date_to, today_iso=today.isoformat(), q=q,
                inr=TR.inr, dr_cr=TR.dr_cr, fmt=_fmt, vurl=_voucher_url, qs=_q(), config=shell_config(back="history"), **extra)


@tally_bp.route("/tally/r/daybook")
def r_daybook():
    today, date_from, date_to = _period()
    vtype = request.args.get("type") if request.args.get("type") in VOUCHER_TYPES else None
    verified = request.args.get("verified") if request.args.get("verified") in ("yes", "no") else None       # 8.3
    rows, total = TR.day_book_rows(date_from, date_to, vtype, verified=verified)
    # Sales bill ke saamne uska voucher type (Bill Sales, Cash Sales...) dikhana hai; invoice id -> naam
    sales_types = dict(db.session.query(SalesInvoice.id, SalesVoucherType.name).join(SalesVoucherType, SalesInvoice.sales_type_id == SalesVoucherType.id).all())
    return render_template("tally_r_daybook.html", rows=rows, total=total, vtype=vtype, vtypes=list(VOUCHER_TYPES), sales_types=sales_types, verified=verified, ver_urls=VER.urls,
                           **_ctx("Day Book", date_from, date_to, today))


@tally_bp.route("/tally/r/trial_balance")
def r_trial_balance():
    today, _from, date_to = _period()
    rows, total_dr, total_cr = TR.trial_balance_rows(date_to)
    start, _end = fy_bounds(current_fy(date_to))
    return render_template("tally_r_tb.html", rows=rows, total_dr=total_dr, total_cr=total_cr, **_ctx("Trial Balance", start, date_to, today, single=True))


# 8.4: Branch Accounts. Tally jaisa: branch = "Branch / Divisions" group ka ledger. Branch ko bheja paisa = Payment (Dr), wapas aaya = Receipt (Cr),
# baaki = ledger ka balance. Ye wahi Group Summary hai, bas branch ke naam se: Given / Returned / Balance. Koi nayi table nahi.
@tally_bp.route("/tally/r/branches")
def r_branches():
    today, date_from, date_to = _period()
    group = ChartOfAccountsGroup.query.filter_by(name="Branch / Divisions", is_deleted=False).first()
    rows, total = TR.group_summary(group, date_from, date_to) if group is not None else ([], {"open": 0, "dr": 0, "cr": 0, "close": 0})
    if group is not None:       # jis branch me is period me kuch nahi hua wo bhi list me rahe (balance 0), warna "branch hai hi nahi" lagta hai
        shown = {r["obj"].id for r in rows if r["kind"] == "ledger"}
        for ledger in Ledger.query.filter_by(group_id=group.id, is_active=True).order_by(Ledger.name).all():
            if ledger.id not in shown:
                rows.append({"kind": "ledger", "obj": ledger, "open": 0, "dr": 0, "cr": 0, "close": 0})
    return render_template("tally_r_branches.html", group=group, rows=rows, total=total, **_ctx("Branch Accounts", date_from, date_to, today))


# 8.5: Cash Flow (Display More Reports, C): mahine-wise Inflow / Outflow / Nett Flow. Mahine par Enter = Cash Flow Summary (kis group se aaya / gaya).
# Asli TallyPrime ki screen dekh kar banaya (laptop wale session se). Hisaab tally_reports.cash_flow / cash_flow_summary me.
@tally_bp.route("/tally/r/cash_flow")
def r_cash_flow():
    today, date_from, date_to = _period()
    months, totals = TR.cash_flow(date_from, date_to)
    return render_template("tally_r_cashflow.html", months=months, totals=totals, **_ctx("Cash Flow", date_from, date_to, today))


@tally_bp.route("/tally/r/cash_flow/summary")
def r_cash_flow_summary():
    today, date_from, date_to = _period()
    data = TR.cash_flow_summary(date_from, date_to)
    rows = list(zip_longest(data["inflow"], data["outflow"]))
    return render_template("tally_r_cashflow_summary.html", data=data, rows=rows, **_ctx("Cash Flow Summary", date_from, date_to, today))


# 8.5: Funds Flow (Display More Reports, F): mahine-wise Working Capital Opening / Closing / Funds Flow. Ratio Analysis ke Working Capital par Enter yahi kholta hai.
@tally_bp.route("/tally/r/funds_flow")
def r_funds_flow():
    today, date_from, date_to = _period()
    months, totals = TR.funds_flow(date_from, date_to)
    return render_template("tally_r_fundsflow.html", months=months, totals=totals, **_ctx("Funds Flow", date_from, date_to, today))


# 8.5: Ratio Analysis (Gateway > Reports, R): baayen Principal Groups, daayen Principal Ratios, jaisa asli TallyPrime me. Hisaab tally_reports.ratio_analysis me.
@tally_bp.route("/tally/r/ratios")
def r_ratios():
    today, date_from, date_to = _period()
    data = TR.ratio_analysis(date_from, date_to, today)
    # F12 (Configure) = Show Explanation: Yes / No. Bracket wali lines (formula) dikhao ya chhupao; URL me ?explain=0
    explain = request.args.get("explain") != "0"
    args = request.args.to_dict()
    args["explain"] = "1" if not explain else "0"
    return render_template("tally_r_ratios.html", groups=data["groups"], ratios=data["ratios"], days=data["days"], explain=explain,
                           explain_url=url_for("tally.r_ratios", **args), **_ctx("Ratio Analysis", date_from, date_to, today))

@tally_bp.route("/tally/r/group/<int:group_id>")
def r_group(group_id):
    today, date_from, date_to = _period()
    group = db.get_or_404(ChartOfAccountsGroup, group_id)
    rows, total = TR.group_summary(group, date_from, date_to)
    return render_template("tally_r_group.html", group=group, rows=rows, total=total, **_ctx("Group Summary", date_from, date_to, today))


@tally_bp.route("/tally/r/ledger/<int:ledger_id>")
def r_ledger(ledger_id):
    today, date_from, date_to = _period()
    ledger = db.get_or_404(Ledger, ledger_id)
    opening, rows, dr_total, cr_total, closing = TR.ledger_vouchers(ledger, date_from, date_to)
    ctx = _ctx("Ledger Vouchers", date_from, date_to, today)
    return render_template("tally_r_ledger.html", ledger=ledger, view="vouchers", party=party_of(ledger), opening=opening, rows=rows,
                           dr_total=dr_total, cr_total=cr_total, closing=closing, share=SH.report_info("Account statement", ctx["period"], ledger, closing=closing), **ctx)


# 5.3: usi ledger ke do aur roop — F6 mahine-wise, F5 bill-wise (sirf party ledger)
@tally_bp.route("/tally/r/ledger/<int:ledger_id>/monthly")
def r_ledger_monthly(ledger_id):
    today, date_from, date_to = _period()
    ledger = db.get_or_404(Ledger, ledger_id)
    opening, rows, dr_total, cr_total, closing = TR.ledger_monthly(ledger, date_from, date_to)
    ctx = _ctx("Ledger Monthly Summary", date_from, date_to, today)
    return render_template("tally_r_ledger_monthly.html", ledger=ledger, view="monthly", party=party_of(ledger), opening=opening, rows=rows,
                           dr_total=dr_total, cr_total=cr_total, closing=closing, share=SH.report_info("Monthly summary", ctx["period"], ledger, closing=closing), **ctx)


@tally_bp.route("/tally/r/ledger/<int:ledger_id>/bills")
def r_ledger_bills(ledger_id):
    today, _from, as_on = _period()
    ledger = db.get_or_404(Ledger, ledger_id)
    party = party_of(ledger)
    if party is None:
        abort(404)
    rows, balance = TR.ledger_bills(ledger, as_on)
    ctx = _ctx("Ledger Outstandings", as_on, as_on, today, single=True)
    return render_template("tally_r_ledger_bills.html", ledger=ledger, view="bills", party=party, rows=rows, balance=balance,
                           share=SH.report_info("Outstanding statement", ctx["period"], ledger, bills=rows, balance=balance), **ctx)


@tally_bp.route("/tally/r/profit_loss")
def r_profit_loss():
    today, date_from, date_to = _period()
    pl = TR.profit_loss(date_from, date_to)
    return render_template("tally_r_pl.html", pl=pl, trading=_pairs(_flat(pl["left1"]), _flat(pl["right1"])), pnl=_pairs(_flat(pl["left2"]), _flat(pl["right2"])),
                           **_ctx("Profit & Loss A/c", date_from, date_to, today))


@tally_bp.route("/tally/r/balance_sheet")
def r_balance_sheet():
    today, _from, date_to = _period()
    start, _end = fy_bounds(current_fy(date_to))
    detail = request.args.get("detail") == "1"          # Alt+F1: Detailed <-> Condensed
    bs = TR.balance_sheet(date_to, detail, start)
    pl_url = url_for("tally.r_profit_loss", **{"from": start.isoformat(), "to": date_to.isoformat()})
    profit_line = [{"text": "Profit & Loss A/c", "amt": bs["profit"], "bold": True, "href": pl_url}]
    if detail:
        profit_line += [{"text": "Opening Balance", "sub": bs["profit_opening"], "level": 1, "ledger": True},
                        {"text": "Current Period", "sub": bs["profit_current"], "level": 1, "ledger": True, "href": pl_url}]
    pairs = _pairs(_flat_bs(bs["liabilities"], detail, profit_line), _flat_bs(bs["assets"], detail))
    toggle = dict(_q(), **({} if detail else {"detail": "1"}))
    return render_template("tally_r_bs.html", bs=bs, pairs=pairs, detail=detail, toggle_url=url_for("tally.r_balance_sheet", **toggle),
                           **_ctx("Balance Sheet", start, date_to, today, single=True))


# ---------------- Outstandings (Receivables / Payables) ----------------

OUT_NAMES = {"receivable": "Receivable", "payable": "Payable"}


# 5.4: Tally ki "Bills Receivable / Payable" (bill-wise, default) aur F5 se party-wise ageing
def _outstanding(kind):
    today, _from, as_on = _period()
    parties, totals = TR.outstanding(kind, as_on)
    view = "party" if request.args.get("view") == "party" else "bills"
    if view == "party":
        parties.sort(key=lambda p: (-(p["b1"] + p["b2"] + p["b3"] + p["b4"]), p["ledger"].name.lower()))       # sabse zyada late wala upar
        title, bills = "Ledger Outstandings - %ss" % OUT_NAMES[kind], []
    else:
        title = "Bills " + OUT_NAMES[kind]
        bills = sorted(((p["ledger"], r) for p in parties for r in p["rows"]),                                  # tareekh se; On Account aakhir me
                       key=lambda x: (x[1]["date"] is None, x[1]["date"] or date.min, x[0].name.lower(), x[1]["ref"]))
    return render_template("tally_r_out.html", kind=kind, view=view, parties=parties, bills=bills, totals=totals,
                           bills_total=sum(r["pending"] for _ledger, r in bills), **_ctx(title, as_on, as_on, today, single=True))


def _outstanding_party(kind, ledger_id):
    today, _from, as_on = _period()
    parties, _totals = TR.outstanding(kind, as_on)
    party = next((p for p in parties if p["ledger"].id == ledger_id), None)
    if party is None:
        abort(404)
    ctx = _ctx("Ledger Outstandings", as_on, as_on, today, single=True)
    balance = sum(r["pending"] for r in party["rows"])
    return render_template("tally_r_out_party.html", kind=kind, party=party, balance=balance,
                           share=SH.report_info("Outstanding statement", ctx["period"], party["ledger"], bills=party["rows"], balance=balance), **ctx)


@tally_bp.route("/tally/r/receivables")
def r_receivables():
    return _outstanding("receivable")


@tally_bp.route("/tally/r/payables")
def r_payables():
    return _outstanding("payable")


@tally_bp.route("/tally/r/receivables/<int:ledger_id>")
def r_receivable_party(ledger_id):
    return _outstanding_party("receivable", ledger_id)


@tally_bp.route("/tally/r/payables/<int:ledger_id>")
def r_payable_party(ledger_id):
    return _outstanding_party("payable", ledger_id)


# ---------------- Ledger / Cash-Bank Book: pehle ledger chuno (Tally ka "Select Ledger"), phir Ledger Vouchers ----------------

def _ledger_pick(title, ledgers):
    _today, _from, date_to = _period()
    balances = TR.ledger_balances(date_to)
    items = []
    for l in ledgers:                                               # naam ke saamne group aur baaki rakam (5.3)
        cents = balances.get(l.id, 0)
        right = "%s  |  %s" % (l.group.name, TR.dr_cr(cents)) if cents else l.group.name
        items.append({"id": l.id, "label": l.name, "right": right, "url": url_for("tally.r_ledger", ledger_id=l.id, **_q())})
    back = url_for("tally.account_books" if request.args.get("via") == "books" else "tally.gateway")
    return render_template("tally_pick.html", items=items, title="List of Ledgers", heading=title, back=back, config=shell_config(back=back),
                           note="Balances are as on %s." % _fmt(date_to))


@tally_bp.route("/tally/r/ledgers")
def r_ledger_pick():
    return _ledger_pick("Ledger Vouchers", Ledger.query.filter_by(is_active=True).order_by(Ledger.name).all())


# Go To (Alt+G) me ledger ko naam se kholna: list tab mangti hai jab Go To khulta hai (har page ke config me saare ledger nahi bharte).
# Sirf wahi dekh sakta hai jo ledger report khol sakta hai (guard_map me tally.goto_ledgers ki wahi permission)
@tally_bp.route("/tally/goto/ledgers")
def goto_ledgers():
    items = []
    for ledger in Ledger.query.filter_by(is_active=True).order_by(Ledger.name).all():
        items.append([ledger.name, url_for("tally.r_ledger", ledger_id=ledger.id, **_q()), "Ledger: " + (ledger.group.name if ledger.group else "")])
    return jsonify(items)


# 5.7: Tally jaisi Cash/Bank Books — group aur ledger ke closing balance. Ledger -> Monthly Summary -> us mahine ke vouchers
@tally_bp.route("/tally/r/cashbook")
def r_cashbook():
    today, date_from, date_to = _period()
    sections = TR.cash_bank_book(date_to)
    balances = [cents for section in sections for _ledger, cents in section["rows"]]
    return render_template("tally_r_cashbook.html", sections=sections, dr_total=sum(c for c in balances if c > 0), cr_total=-sum(c for c in balances if c < 0),
                           **_ctx("Cash/Bank Books", date_from, date_to, today))


# 7.6: Cheque Register (Banking me). Tally ke voucher me bhare cheque + ERP ki "Cheque" mode wali Receipt / Payment. Alt+B se ek bank
@tally_bp.route("/tally/r/cheques")
def r_cheques():
    today, date_from, date_to = _period()
    bank_id = request.args.get("bank", type=int) or None
    rows, dr_total, cr_total = INS.register(date_from, date_to, bank_id)
    banks = INS.banks()
    bank = next((b for b in banks if b.id == bank_id), None)
    return render_template("tally_r_cheques.html", rows=rows, dr_total=dr_total, cr_total=cr_total, bank=bank, banks=[{"label": b.name, "data": b.id} for b in banks],
                           today=today, **_ctx("Cheque Register", date_from, date_to, today))


# ---------------- Voucher display (read-only): auto vouchers + item-wise detail ----------------

@tally_bp.route("/tally/voucher/<int:voucher_id>")
def voucher_view(voucher_id):
    from app.accounts.vouchers import source_text
    v = db.get_or_404(Voucher, voucher_id)
    if v.status == "Deleted":
        from flask import abort
        abort(404)
    today = today_ist()
    cancel_url = None
    if v.status == "Posted" and v.reverses_voucher_id is None:         # sales invoice / credit note ka cancel yahin se (document cancel, voucher ulta apne aap)
        endpoint = {"sales_invoice": "tally.sales_cancel", "sales_return": "tally.credit_cancel", "purchase_invoice": "tally.purchase_cancel", "purchase_return": "tally.debit_cancel"}.get(v.source_type)
        if endpoint and allowed(endpoint, "POST"):
            cancel_url = url_for(endpoint, **({"invoice_id": v.source_id} if endpoint in ("tally.sales_cancel", "tally.purchase_cancel") else {"return_id": v.source_id}))
    invoice = db.session.get(SalesInvoice, v.source_id) if v.source_type == "sales_invoice" else None
    type_name = invoice.sales_type.name if invoice is not None and invoice.sales_type else v.voucher_type
    # 6.3: chalu Sales bill ka Tally jaisa Tax Invoice (Alt+P)
    print_url = share = einvoice_url = None
    if invoice is not None and invoice.status == "Posted" and v.status == "Posted" and allowed("tally.einvoice"):
        einvoice_url = url_for("tally.einvoice", invoice_id=invoice.id)          # 6.5: Ctrl+I
    if invoice is not None and invoice.status == "Posted" and v.status == "Posted" and allowed("sales_invoices.invoices_print", "GET"):
        print_url = url_for("sales_invoices.invoices_print", invoice_id=invoice.id, format="tally")
        share = SH.invoice_info(invoice, pdf_url=url_for("sales_invoices.invoices_print", invoice_id=invoice.id, format="tally", print=1))   # 6.4: Alt+M
    verify_url, unverify_url = VER.urls(v)
    return render_template("tally_voucher_view.html", verify_url=verify_url, unverify_url=unverify_url, print_url=print_url, share=share, einvoice_url=einvoice_url, invoice=invoice, type_name=type_name, v=v, items=TR.voucher_items(v), source=source_text(v), config=shell_config(back="history"), cancel_url=cancel_url,
                           inr=lambda amount: TR.inr(round(float(amount) * 100)), fmt=_fmt, can_alter=_voucher_url(v) is not None and "/alter" in (_voucher_url(v) or ""),
                           today_iso=today.isoformat())

# ---------------- Template helpers ----------------

def _voucher_url(voucher):
    # Haath ka voucher aur user ko Edit ho to Tally Alter screen, warna purana voucher view
    from app.accounts.manual import MANUAL_SOURCE
    from app.tally.routes import allowed
    if voucher.source_type == MANUAL_SOURCE and voucher.status == "Posted" and voucher.reverses_voucher_id is None and allowed("tally.voucher_alter"):
        return url_for("tally.voucher_alter", voucher_id=voucher.id)
    return url_for("tally.voucher_view", voucher_id=voucher.id) if allowed("tally.voucher_view") else None


def _flat(rows, ledger_sub=True):
    # P&L ki (group + ledgers) rows ko seedhi lines me: group bold (amount), ledger italic (chhota amount)
    lines = []
    for r in rows:
        if "special" in r:
            lines.append({"text": r["special"], "amt": r["amount"], "bold": True})
            continue
        lines.append({"text": r["group"].name, "amt": r["amount"], "bold": True, "href": url_for("tally.r_group", group_id=r["group"].id, **_q())})
        for l in r["ledgers"]:
            lines.append({"text": l["ledger"].name, "sub": l["amount"], "italic": True, "href": url_for("tally.r_ledger", ledger_id=l["ledger"].id, **_q())})
    return lines


def _flat_bs(entries, detail, extra=None):
    lines = []
    for e in entries:
        lines.append({"text": e["group"].name, "amt": e["amount"], "bold": True, "href": url_for("tally.r_group", group_id=e["group"].id, **_q())})
        for s in e["lines"]:
            if "group" in s:
                text, href = s["group"].name, url_for("tally.r_group", group_id=s["group"].id, **_q())
            else:
                text, href = s["ledger"].name, url_for("tally.r_ledger", ledger_id=s["ledger"].id, **_q())
            # "ledger" wali line Detailed view me alag rang me dikhti hai
            lines.append({"text": text, "sub": s["amount"], "italic": True, "href": href, "level": s["level"], "ledger": detail and "ledger" in s})
    return lines + (extra or [])


def _q():
    # Drill-down links me period saath jaata hai
    return {k: request.args[k] for k in ("from", "to") if request.args.get(k)}


def _pairs(left, right):
    from itertools import zip_longest
    return list(zip_longest(left, right))