# Accounts T2: Tally-style shell (Gateway of Tally). URL /tally. Permission key "tally" (Accounts -> "Tally view").
# Abhi ye sirf Gateway menu + keyboard layer (Alt+G, F4-F9, Esc) deta hai; asli screens aage ke steps me (T3 masters, T4 vouchers, T5 reports).
# Tab tak menu ke items purane Accounts pages par jaate hain, taaki shell se kuch toot na jaye. Menu item sirf tab dikhta hai jab user ke paas us page ki permission ho.
from datetime import date

from flask import Blueprint, jsonify, render_template, request, session, url_for

from app.accounts.fy import current_fy, fy_bounds
from app.auth import guard_map, service as auth_service
from app.models import SalesInvoice
from app.production_orders.scheduler import today_ist

tally_bp = Blueprint("tally", __name__, template_folder="templates")

COMPANY = "Nrupex Industries"      # abhi fixed naam; company master baad me

# Menu ki har line: ("h", heading) / (label, endpoint, kwargs) / ("gap",)
# 7.1: Gateway asli TallyPrime jaisa chhota. Baaki sab uske andar ke menu me (app/tally/menus.py).
MENU = [
    ("h", "Masters"),
    ("Create", "tally.create_menu", {}),
    ("Alter", "tally.alter_menu", {}),
    ("Chart of Accounts", "tally.display_menu", {}),
    ("gap",),
    ("h", "Transactions"),
    ("Vouchers", "tally.voucher_menu", {}),
    ("Day Book", "tally.r_daybook", {}),
    ("Sales Waiting Approval", "tally.sales_waiting", {}),      # ye dono Gateway par tabhi dikhte hain jab kuch atka ho
    ("Return Requests", "tally.returns_list", {}),
    ("gap",),
    ("h", "Utilities"),
    ("Banking", "tally.banking", {}),
    ("gap",),
    ("h", "Reports"),
    ("Balance Sheet", "tally.r_balance_sheet", {}),
    ("Profit & Loss A/c", "tally.r_profit_loss", {}),
    ("Stock Summary", "tally.r_stock", {}),
    ("Ratio Analysis", "tally.r_ratios", {}),               # 8.5
    ("gap",),
    ("Display More Reports", "tally.more_reports", {}),
    ("Dashboard", "dashboard.dashboard_page", {}),
    ("Quit", "dashboard.dashboard_page", {}),
]

# Create / Alter / Chart of Accounts ke andar "Statutory"
MASTER_STATUTORY = [
    ("h", "Statutory"),
    ("GST Details", "tally.company_gst_form", {}),
    ("GST Rates", "tally.gst_rates_list", {}),
    ("HSN Codes", "tally.hsn_list", {}),
]

# Vouchers ke andar (Contra / Payment / Receipt / Journal vouchers.py khud jodta hai)
VOUCHER_SCREENS = [
    ("Sales Voucher (F8)", "tally.sales_new", {}),
    ("Purchase Voucher (F9)", "tally.purchase_new", {}),
    ("Credit Note (Alt+F6)", "tally.credit_new", {}),
    ("Debit Note (Alt+F5)", "tally.debit_new", {}),
    ("Stock Journal (Alt+F7)", "tally.r_stockjournal", {}),
    ("gap",),
    ("Sales Waiting Approval", "tally.sales_waiting", {}),
    ("Return Requests", "tally.returns_list", {}),
]

# 7.3: order aur delivery / receipt note (client ki key list me Ctrl+F8/F9, Alt+F8/F9). Ye ERP ke page kholte hain; ORDER_KEYS isi kram me
ORDER_SCREENS = [
    ("Sales Order (Ctrl+F8)", "quotations.quotations_new", {}),
    ("Purchase Order (Ctrl+F9)", "purchase_orders.purchase_orders_list", {}),
    ("Delivery Note (Alt+F8)", "dispatch.dispatch_list", {}),
    ("Receipt Note (Alt+F9)", "grns.grns_list", {}),
]
ORDER_KEYS = ["CF8", "CF9", "AF8", "AF9"]

MORE_REPORTS = [
    ("Trial Balance", "tally.r_trial_balance", {}),
    ("Day Book", "tally.r_daybook", {}),
    ("Cash Flow", "tally.r_cash_flow", {}),                 # 8.5
    ("Funds Flow", "tally.r_funds_flow", {}),               # 8.5
    ("gap",),
    ("Account Books", "tally.account_books", {}),
    ("Statements of Accounts", "tally.statements", {}),
    ("Inventory Books", "tally.inventory_books", {}),
    ("Statutory Reports", "tally.statutory_reports", {}),
]

REGISTERS = [
    ("h", "Registers"),
    ("Contra Register", "tally.r_daybook", {"type": "Contra"}),
    ("Payment Register", "tally.r_daybook", {"type": "Payment"}),
    ("Receipt Register", "tally.r_daybook", {"type": "Receipt"}),
    ("Sales Register", "tally.r_daybook", {"type": "Sales"}),
    ("Purchase Register", "tally.r_daybook", {"type": "Purchase"}),
    ("Journal Register", "tally.r_daybook", {"type": "Journal"}),
    ("Debit Note Register", "tally.r_daybook", {"type": "Debit note"}),
    ("Credit Note Register", "tally.r_daybook", {"type": "Credit note"}),
]

# via=books: yahan se khuli list par Esc dabane par wapas Account Books
ACCOUNT_BOOKS = [
    ("Cash / Bank Book", "tally.r_cashbook", {"via": "books"}),
    ("Ledger", "tally.r_ledger_pick", {"via": "books"}),
    ("gap",),
] + REGISTERS

STATEMENTS = [
    ("h", "Outstandings"),
    ("Receivables", "tally.r_receivables", {}),
    ("Payables", "tally.r_payables", {}),
    ("h", "Branches"),
    ("Branch Accounts", "tally.r_branches", {}),            # 8.4
]

INVENTORY_BOOKS = [
    ("Stock Journal (Alt+F7)", "tally.r_stockjournal", {}),
    ("h", "Orders and Delivery"),
    ("Quotations (Sales Orders)", "tally.r_quotations", {}),
    ("Dispatch (Delivery Notes)", "dispatch.dispatch_list", {}),
    ("Purchase Orders", "tally.r_purchase_orders", {}),
]

STATUTORY_REPORTS = [
    ("h", "GST Reports"),
    ("GSTR-1", "tally.r_gstr1", {}),
    ("GSTR-3B", "tally.r_gstr3b", {}),
    ("GSTR-2B Reconciliation", "tally.r_gstr2b", {}),
    ("GST Annual Computation", "tally.r_gst_annual", {}),
]

BANKING = [
    ("Cash / Bank Book", "tally.r_cashbook", {}),
    ("Cheque Register", "tally.r_cheques", {}),         # 7.6
]

# Menu ke hotkey jahan pehla akshar nahi chalta (TallyPrime jaisa: H = Chart of Accounts, K = Day Book, N = Banking). "" = koi hotkey nahi
HOTKEYS = {"Chart of Accounts": "h", "Day Book": "k", "Sales Waiting Approval": "w", "Return Requests": "e", "Contra Register": "o", "Banking": "n", "Dashboard": "o", "Cheque Register": "h",
           "GST Details": "d", "GST Rates": "r", "HSN Codes": "h",
           "Purchase Voucher (F9)": "u", "Credit Note (Alt+F6)": "n", "Debit Note (Alt+F5)": "d", "Stock Journal (Alt+F7)": "t",
           "Statutory Reports": "o", "Purchase Register": "u", "Debit Note Register": "d", "Credit Note Register": "n",
           "Quotations (Sales Orders)": "o", "Dispatch (Delivery Notes)": "d",
           "Sales Order (Ctrl+F8)": "o", "Purchase Order (Ctrl+F9)": "h", "Delivery Note (Alt+F8)": "l", "Receipt Note (Alt+F9)": "i",
           "GSTR-1": "1", "GSTR-3B": "3", "GSTR-2B Reconciliation": "2", "GST Annual Computation": "a"}

# Tally ke F-keys: F4 Contra, F5 Payment, F6 Receipt, F7 Journal. F8 / F9 = Sales / Purchase voucher (shell_config me)
FKEYS = {"F4": "Contra", "F5": "Payment", "F6": "Receipt", "F7": "Journal"}


# Go To (Alt+G) me menu ke alawa seedhe kaam bhi: (label, endpoint, kwargs)
# 7.4: accounting voucher seedhe Go To se (menu me vouchers.py khud jodta hai, isliye upar ki lists me nahi)
GOTO_VOUCHERS = [("%s Voucher (%s)" % (name, key), "tally.voucher_new", {"vslug": name.lower()}) for key, name in FKEYS.items()]

EXTRA_GOTO = [
    ("Ledger Vouchers", "tally.r_ledger_pick", {}),
    ("All Groups and Ledgers", "tally.chart", {}),
    ("Create Ledger", "tally.ledger_new", {}),
    ("Alter Ledger", "tally.pick_alter", {"kind": "ledger"}),
    ("Create Group", "tally.group_new", {}),
    ("Alter Group", "tally.pick_alter", {"kind": "group"}),
    ("Voucher Types", "tally.voucher_types", {}),
    ("Create Sales Voucher Type", "tally.sales_type_new", {}),
    ("Export to TallyPrime (XML)", "tally.export_tally", {}),
]


# 7.2: upar ki patti ke menu. (label, khulne wala page, jis permission se dikhe, uska method). page None = koi URL nahi, tally.js dabba kholta hai
TOP_MENUS = {
    "company": [("Company GST Details", "tally.company_gst_form", "tally.company_gst_form", "GET"),
                ("Change Current Period (Alt+F2)", None, None, None),
                ("Users", "admin_users.users_list", "admin_users.users_list", "GET"),
                ("Roles", "admin_roles.roles_list", "admin_roles.roles_list", "GET"),
                ("Change Password", "auth.change_password", "auth.change_password", "GET")],
    "data": [("Audit Log", "admin_audit.audit_page", "admin_audit.audit_page", "GET")],
    # 8.2: CA ko Tally file. Report par Alt+E ab bhi Excel hi deta hai (us screen ka apna shortcut pehle chalta hai)
    "export": [("Tally XML for CA (masters + vouchers)", "tally.export_tally", "tally.export_tally", "GET")],
    "import": [("GSTR-2B (file from the GST portal)", "tally.r_gstr2b", "tally.gstr2b_upload", "POST")],
}


def top_menus():
    return {name: [[label, url_for(page) if page else ""] for label, page, check, method in rows if check is None or allowed(check, method)]
            for name, rows in TOP_MENUS.items()}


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


def menu_items(entries):
    # Menu template ke liye (label, url, hotkey). Jo user khol nahi sakta wo hata dete hain, aur khaali heading / faltu gap bhi
    items, waiting = [], []
    for entry in entries:
        if len(entry) < 3:                      # heading / gap: tabhi jodenge jab neeche koi item aaye
            if entry[0] == "h":
                waiting = [w for w in waiting if w[0] != "h"]
            waiting.append(entry)
        elif allowed(entry[1]):
            label, endpoint, kwargs = entry
            items += waiting if items else [w for w in waiting if w[0] != "gap"]
            waiting = []
            items.append((label, url_for(endpoint, **kwargs), HOTKEYS.get(label, label[0])))
    return items


# ---------------- 5.2: Current Period (Alt+F2) ----------------
# Tally jaisa: ek baar saal / period chuno to saari reports usi par khulti hain. Session me rakhte hain (login par wapas chalu saal).
# F2 alag hai: wo sirf us ek report ka period badalta hai (URL me from / to).

def saved_period():
    """Alt+F2 se chuna hua (from, to), ya None = chalu saal."""
    try:
        first, last = [date.fromisoformat(text) for text in session["tally_period"]]
    except (KeyError, TypeError, ValueError):
        return None
    return (first, last) if first <= last else None


def current_period(today):
    """Reports ka default (from, to): chuna hua period, warna 1 April se aaj tak."""
    return saved_period() or (fy_bounds(current_fy(today))[0], today)


def shell_config(back=None):
    """Har Tally page ke liye JS config: Go To list + F-key links + Esc ka back URL (None = Gateway)."""
    # Go To = saare menu (andar wale bhi) + EXTRA_GOTO; ek hi page do baar na aaye
    everything = MENU + GOTO_VOUCHERS + VOUCHER_SCREENS + MORE_REPORTS + REGISTERS + STATEMENTS + INVENTORY_BOOKS + STATUTORY_REPORTS + BANKING + MASTER_STATUTORY + ORDER_SCREENS
    goto, seen = [], set()
    for label, endpoint, kwargs in [m for m in everything if len(m) == 3 and m[1] != "dashboard.dashboard_page"] + EXTRA_GOTO:
        if allowed(endpoint):
            url = url_for(endpoint, **kwargs)
            if url not in seen:
                seen.add(url)
                goto.append([label, url])
    keys = {key: url_for("tally.voucher_new", vslug=vtype.lower()) for key, vtype in FKEYS.items()} if allowed("tally.voucher_new") else {}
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
    # 7.3: F10 = saare voucher type, aur order / note ke keys
    if allowed("tally.voucher_menu"):
        keys["F10"] = url_for("tally.voucher_menu")
    for name, (_, endpoint, kwargs) in zip(ORDER_KEYS, ORDER_SCREENS):
        if allowed(endpoint):
            keys[name] = url_for(endpoint, **kwargs)
    today = today_ist()
    first, last = saved_period() or fy_bounds(current_fy(today))
    period = {"from": first.isoformat(), "to": last.isoformat(), "today": today.isoformat(), "url": url_for("tally.set_period")}
    ledgers_url = url_for("tally.goto_ledgers") if allowed("tally.goto_ledgers") else ""       # Go To me ledger naam se kholne ki list
    return {"goto": goto, "ledgers": ledgers_url, "keys": keys, "top": top_menus(),"back": back or url_for("tally.gateway"), "gateway": url_for("tally.gateway"), "period": period}


@tally_bp.route("/tally/period", methods=["POST"])
def set_period():
    today = today_ist()
    try:
        first, last = date.fromisoformat(request.form.get("from", "")), date.fromisoformat(request.form.get("to", ""))
    except ValueError:
        return jsonify(success=False, error="Enter valid dates."), 400
    if first > last or first.year < 2000 or last.year > 2100:
        return jsonify(success=False, error="Enter a valid period."), 400
    year_first, year_last = fy_bounds(current_fy(today))
    if first == year_first and last in (today, year_last):
        session.pop("tally_period", None)      # chalu saal = default (aaj tak); aaj ki tareekh par atka na rahe
    else:
        session["tally_period"] = [first.isoformat(), last.isoformat()]
    shown = saved_period() or (year_first, year_last)      # pages isi ko Current Period dikhate hain
    return jsonify(success=True, **{"from": shown[0].isoformat(), "to": shown[1].isoformat()})


@tally_bp.route("/tally")
def gateway():
    today = today_ist()
    first, last = saved_period() or fy_bounds(current_fy(today))
    from app.tally.returns import waiting_for_me      # Gateway par "Return Requests (2)" dikhane ke liye
    waiting = {"tally.sales_waiting": SalesInvoice.query.filter_by(status="Waiting approval", is_deleted=False).count(),
               "tally.returns_list": len(waiting_for_me())}
    entries = [m for m in MENU if len(m) < 3 or waiting.get(m[1], 1)]      # 0 atke hon to wo line hi mat dikhao
    counts = {url_for(endpoint): number for endpoint, number in waiting.items()}
    return render_template("tally_gateway.html", active_nav="tally", items=menu_items(entries), counts=counts, fkeys=FKEYS, company=COMPANY, today=today,
                           period=f"{first.day}-{first:%b}-{first.year} to {last.day}-{last:%b}-{last.year}",
                           config=shell_config(back=url_for("dashboard.dashboard_page")))
