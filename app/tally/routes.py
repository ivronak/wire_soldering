# Accounts T2: Tally-style shell (Gateway of Tally). URL /tally. Permission key "tally" (Accounts -> "Tally view").
# Abhi ye sirf Gateway menu + keyboard layer (Alt+G, F4-F9, Esc) deta hai; asli screens aage ke steps me (T3 masters, T4 vouchers, T5 reports).
# Tab tak menu ke items purane Accounts pages par jaate hain, taaki shell se kuch toot na jaye. Menu item sirf tab dikhta hai jab user ke paas us page ki permission ho.
from flask import Blueprint, render_template, url_for

from app.accounts.fy import current_fy, fy_bounds
from app.auth import guard_map, service as auth_service
from app.production_orders.scheduler import today_ist

tally_bp = Blueprint("tally", __name__, template_folder="templates")

COMPANY = "Nrupex Industries"      # abhi fixed naam; company master baad me

# Gateway menu: ("h", heading) / (label, endpoint, kwargs) / ("gap",). Label ka pehla akshar underline hota hai (hotkey).
MENU = [
    ("h", "Masters"),
    ("Create", "tally.create_menu", {}),
    ("Alter", "tally.alter_menu", {}),
    ("Display", "tally.display_menu", {}),
    ("Chart of Accounts", "tally.chart", {}),
    ("GST Details", "tally.company_gst_form", {}),
    ("GST Rates", "tally.gst_rates_list", {}),
    ("HSN Codes", "tally.hsn_list", {}),
    ("gap",),
    ("h", "Transactions"),
    ("Accounting Vouchers", "tally.voucher_menu", {}),
    ("Day Book", "tally.r_daybook", {}),
    ("Stock Journal (Alt+F7)", "tally.r_stockjournal", {}),
    ("gap",),
    ("h", "Sales and Purchase"),
    ("Sales Voucher (F8)", "tally.sales_new", {}),
    ("Credit Note (Alt+F6)", "tally.credit_new", {}),
    ("Sales Waiting Approval", "tally.sales_waiting", {}),
    ("Return Requests", "tally.returns_list", {}),
    ("Purchase Voucher (F9)", "tally.purchase_new", {}),
    ("Debit Note (Alt+F5)", "tally.debit_new", {}),
    ("Sales Register", "tally.r_daybook", {"type": "Sales"}),
    ("Purchase Register", "tally.r_daybook", {"type": "Purchase"}),
    ("Credit Note Register", "tally.r_daybook", {"type": "Credit note"}),
    ("Debit Note Register", "tally.r_daybook", {"type": "Debit note"}),
    ("Quotations (Sales Orders)", "quotations.quotations_list", {}),
    ("Dispatch (Delivery Notes)", "dispatch.dispatch_list", {}),
    ("Purchase Orders", "purchase_orders.purchase_orders_list", {}),
    ("gap",),
    ("h", "Reports"),
    ("GSTR-1", "tally.r_gstr1", {}),
    ("GSTR-3B", "tally.r_gstr3b", {}),
    ("GSTR-2B Reconciliation", "tally.r_gstr2b", {}),
    ("GST Annual Computation", "tally.r_gst_annual", {}),
    ("Balance Sheet", "tally.r_balance_sheet", {}),
    ("Profit & Loss A/c", "tally.r_profit_loss", {}),
    ("Trial Balance", "tally.r_trial_balance", {}),
    ("Cash / Bank Book", "tally.r_cashbook", {}),
    ("Ledger Vouchers", "tally.r_ledger_pick", {}),
    ("gap",),
    ("Receivables", "tally.r_receivables", {}),
    ("Payables", "tally.r_payables", {}),
    ("gap",),
    ("Quit to ERP", "dashboard.dashboard_page", {}),
]

# Tally ke F-keys: F4 Contra, F5 Payment, F6 Receipt, F7 Journal. F8 / F9 = Sales / Purchase voucher (shell_config me)
FKEYS = {"F4": "Contra", "F5": "Payment", "F6": "Receipt", "F7": "Journal"}


# Go To (Alt+G) me menu ke alawa seedhe kaam bhi: (label, endpoint, kwargs)
EXTRA_GOTO = [
    ("Create Ledger", "tally.ledger_new", {}),
    ("Alter Ledger", "tally.pick_alter", {"kind": "ledger"}),
    ("Create Group", "tally.group_new", {}),
    ("Alter Group", "tally.pick_alter", {"kind": "group"}),
    ("Voucher Types", "tally.voucher_types", {}),
]


def allowed(endpoint, method="GET"):
    # Guard ke SAME rule se: kya current user ye URL khol sakta hai (menu / Go To me sirf wahi dikhte hain jo khul sakte hain)
    user = auth_service.current()
    rule = guard_map.resolve(endpoint, method)
    if user is None or rule is None:
        return False
    if rule.kind in ("public", "login"):
        return True
    if rule.kind == "developer":
        return user.kind == auth_service.KIND_DEVELOPER
    return auth_service.user_can_any(user, rule.keys, rule.level)


def shell_config(back=None):
    """Har Tally page ke liye JS config: Go To list + F-key links + Esc ka back URL (None = Gateway)."""
    entries = [m for m in MENU if len(m) == 3 and m[1] != "dashboard.dashboard_page"] + EXTRA_GOTO
    goto = [[label, url_for(endpoint, **kwargs)] for label, endpoint, kwargs in entries if allowed(endpoint)]
    keys = {key: url_for("tally.voucher_new", vslug=vtype.lower()) for key, vtype in FKEYS.items()} if allowed("tally.voucher_menu") else {}
    if allowed("tally.purchase_new"):       # F9 = Purchase voucher, Alt+F5 = Debit note
        keys["F9"] = url_for("tally.purchase_new")
    elif allowed("tally.r_daybook"):
        keys["F9"] = url_for("tally.r_daybook", type="Purchase")
    if allowed("tally.debit_new"):
        keys["AF5"] = url_for("tally.debit_new")
    if allowed("tally.sales_new"):          # F8 = Sales voucher bharo, Alt+F6 = Credit note (TallyPrime jaisa)
        keys["F8"] = url_for("tally.sales_new")
    elif allowed("tally.r_daybook"):
        keys["F8"] = url_for("tally.r_daybook", type="Sales")
    if allowed("tally.credit_new"):
        keys["AF6"] = url_for("tally.credit_new")
    if allowed("tally.r_stockjournal"):     # Alt+F7 = Stock Journal (TallyPrime jaisa)
        keys["AF7"] = url_for("tally.r_stockjournal")
    return {"goto": goto, "keys": keys, "back": back or url_for("tally.gateway"), "gateway": url_for("tally.gateway")}


@tally_bp.route("/tally")
def gateway():
    today = today_ist()
    first, last = fy_bounds(current_fy(today))
    from app.tally.returns import waiting_for_me      # Gateway par "Return Requests (2)" dikhane ke liye
    return render_template("tally_gateway.html", active_nav="tally", menu=MENU, fkeys=FKEYS, company=COMPANY, today=today,
                           waiting_returns=len(waiting_for_me()),
                           period=f"{first.day}-{first:%b}-{first.year} to {last.day}-{last:%b}-{last.year}",
                           config=shell_config(back=url_for("dashboard.dashboard_page")))
