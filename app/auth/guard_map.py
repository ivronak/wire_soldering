# Phase 0 (P0-4): har URL (endpoint) ko ek permission rule dena — guard (app/auth/guard.py) isi se faisla karta hai.
# Default: blueprint ka apna page key; GET = View (level 1), POST = Edit (level 2). Jo isse alag hai wo OVERRIDES / MULTI me explicit hai.
# DENY-BY-DEFAULT: jis blueprint ka naam BLUEPRINT_PAGE me nahi, uske saare routes band (403) — naya module bina yahan likhe chalega hi nahi.
# Self-check (app/auth/selfcheck.py) har url_map rule ko yahan se milata hai.
from collections import namedtuple

from app.auth import registry as R

V, E = R.LEVEL_VIEW, R.LEVEL_EDIT

# kind: "public" (bina login), "login" (koi bhi logged-in user), "developer" (sirf Developer),
#       "page" (neeche keys me se kisi ek par level chahiye), "party" (vendor / customer document — party type se tay)
# keys: page keys. Ek se zyada ho to user ke paas INME SE KISI EK par level hona kaafi hai (host-page wala rule, flow doc 3.4).
# json: True = anonymous / 403 par HTML redirect nahi, JSON error do (fetch wale routes).
Rule = namedtuple("Rule", ["kind", "keys", "level", "json"])

# blueprint -> page key (blueprint = module jaisa simple case)
BLUEPRINT_PAGE = {
    "accounts": "chart_of_accounts", "vendor_payments": "vendor_payments", "payables": "payables", "vouchers": "vouchers", "ledger_statement": "ledger_statement", "reports": "accounts_reports", "tally": "tally", "aging": "receivables", "charges": "charges", "costing": "costing", "customer_statement": "statement",
    "customers": "customers", "dashboard": "dashboard", "dispatch": "dispatch", "grns": "grns", "inventory": "stock",
    "inward_qc": "inward_qc", "machines": "machines", "material_issues": "material_issues", "material_plan": "material_plan",
    "opening_stock": "opening_stock", "payment_modes": "payment_modes", "payment_terms": "payment_terms",
    "product_categories": "product_categories", "production_lines": "production_lines", "production_orders": "production_orders",
    "production_output": "production_output", "production_planning": "production_planning", "products": "products",
    "purchase_invoices": "purchase_invoices", "purchase_orders": "purchase_orders", "purchase_returns": "purchase_returns",
    "quotations": "quotations", "return_requests": "return_requests", "racks": "racks", "raw_materials": "raw_materials", "receipts": "receipts", "review_stock": "review_stock",
    "rm_categories": "rm_categories", "routing": "routing", "sales_invoices": "invoices", "sales_profit": "profit",
    "sales_returns": "sales_returns", "scrap": "scrap", "states": "states", "stock_adjustments": "stock_adjustments",
    "stock_transfers": "stock_transfers", "tax_rates": "tax_rates", "units": "units", "variance": "variance", "performance_sheet": "performance_sheet",
    "vendor_types": "vendor_types", "vendors": "vendors", "warehouses": "warehouses", "work_stages": "work_stages",
}

# Endpoints jinke bare me "kaun hai" ka sawal hi nahi (login page, static, logout...)
PUBLIC = {"static", "auth.login"}
LOGIN_ONLY = {"home", "auth.logout", "auth.change_password"}
DEVELOPER_ONLY_BLUEPRINTS = {"tour"}       # demo tour: abhi development me hai, Developer-only (flow doc 11 #8)

# JSON / fetch wale endpoints (page ke andar se JS bulata hai): login na ho to HTML redirect ki jagah JSON 401
JSON_ENDPOINTS = {
    "dashboard.machine_detail", "dashboard.machine_assign_check", "dashboard.machine_assign", "dashboard.machine_queue_assign",
    "dashboard.machine_queue_move", "grns.grns_po_lines", "inward_qc.inward_qc_grn_lines", "raw_materials.raw_materials_qc_parameters",
    "production_orders.production_orders_expected", "party_documents.party_documents_list", "party_documents.party_documents_add",
    "party_documents.party_documents_delete",
    # Quotation form ka live "plus / minus vs cost" (sirf farak lautata hai, cost nahi)
    "quotations.quotations_margin",
    # Ye 4 sirf page ke JS (fetch) se chalte hain aur JSON lautate hain (audit 23 Nov): login / permission na ho to JSON 401 / 403
    "raw_materials.raw_materials_qc_parameters_add", "raw_materials.raw_materials_qc_parameters_edit",
    "raw_materials.raw_materials_qc_parameters_delete", "warehouses.warehouses_branches_add",
    # Tally masters ka save: Tally Accept JSON me jawab lete hain
    "tally.voucher_create", "tally.voucher_alter_save", "tally.voucher_cancel", "tally.voucher_delete", "tally.voucher_bills", "tally.voucher_narration",
    "tally.sales_preview", "tally.sales_create", "tally.sales_approve", "tally.sales_cancel", "tally.credit_preview", "tally.credit_create", "tally.credit_cancel", "tally.returns_reject",
    "tally.purchase_preview", "tally.purchase_create", "tally.purchase_cancel", "tally.debit_preview", "tally.debit_create", "tally.debit_cancel",
    "tally.ledger_create", "tally.ledger_update", "tally.ledger_toggle", "tally.group_create", "tally.group_update", "tally.group_delete",
    "tally.sales_type_create", "tally.sales_type_update", "tally.company_gst_save", "tally.gstr1_filed", "tally.gstr3b_filed", "tally.gstr2b_upload", "tally.gstr2b_remove",
    "tally.gst_rate_save", "tally.gst_rate_remove", "tally.hsn_create", "tally.hsn_update", "tally.hsn_remove",
    "tally.set_period", "tally.einvoice_save",
}

# Page key jo blueprint ke default se alag hai (endpoint -> keys, level). level None = method se (GET=View, POST=Edit)
OVERRIDES = {
    # Finished goods blueprint production_output me hai par sidebar (Inventory) me alag page
    "production_output.finished_goods_list": (("finished_goods",), None),
    # Stock valuation cost dikhata hai, isliye stock ledger se alag key
    "inventory.stock_valuation": (("valuation",), None),
    # GET hai par andar tentative DB write + rollback karta hai (SQLite write-lock) -> Edit
    "dashboard.machine_assign_check": (("dashboard",), E),
    # POST hai aur andar tentative DB insert + rollback hota hai (SQLite write-lock) -> Edit (audit 23 Nov). Sirf New order form bulata hai.
    "production_orders.production_orders_expected": (("production_orders",), E),
    # Form kholna (GET) bhi naya quotation banane ka kaam hai -> Edit
    "quotations.quotations_new": (("quotations",), E),
    # Stock adjustment Approve alag special permission (sirf Admin / Developer, user ka faisla 23 Nov)
    "stock_adjustments.stock_adjustments_approve": (("stock_adjustments.approve",), E),
    # Below-cost quotation ka Owner approve: alag special permission (Admin / Developer)
    "quotations.quotations_approve_loss": (("quotations.approve_loss",), E),
    # Dispatch ke Documents panel se invoice banana: Invoices page ka Edit chahiye (Dispatch ka Edit kaafi nahi)
    "dispatch.dispatch_go": (("dispatch",), E),
    # Routing ki scrap photo routing page ki hai, scrap page ki nahi
    "routing.routing_scrap_photo": (("routing",), None),
    # Tally masters (T3): dekhna = Chart of accounts View; Create / Alter form kholna (GET) bhi Edit
    "tally.chart": (("chart_of_accounts",), None), "tally.display_menu": (("chart_of_accounts",), None), "tally.pick_display": (("chart_of_accounts",), None),
    "tally.ledger_view": (("chart_of_accounts",), None), "tally.group_view": (("chart_of_accounts",), None), "tally.voucher_types": (("chart_of_accounts",), None),
    "tally.create_menu": (("chart_of_accounts",), E), "tally.alter_menu": (("chart_of_accounts",), E), "tally.pick_alter": (("chart_of_accounts",), E),
    "tally.ledger_new": (("chart_of_accounts",), E), "tally.ledger_create": (("chart_of_accounts",), E), "tally.ledger_alter": (("chart_of_accounts",), E),
    "tally.ledger_update": (("chart_of_accounts",), E), "tally.ledger_toggle": (("chart_of_accounts",), E),
    "tally.group_new": (("chart_of_accounts",), E), "tally.group_create": (("chart_of_accounts",), E), "tally.group_alter": (("chart_of_accounts",), E),
    "tally.group_update": (("chart_of_accounts",), E), "tally.group_delete": (("chart_of_accounts",), E),
    "tally.sales_type_new": (("chart_of_accounts",), E), "tally.sales_type_create": (("chart_of_accounts",), E),
    "tally.sales_type_alter": (("chart_of_accounts",), E), "tally.sales_type_update": (("chart_of_accounts",), E),
    # 5.2: Alt+F2 sirf apne dekhne ka period badalta hai (data nahi), isliye Tally view ka View kaafi
    "tally.set_period": (("tally",), V),
    # Company ki GST detail: dekhna = Chart of accounts View, save = Edit
    "tally.company_gst_form": (("chart_of_accounts",), None), "tally.company_gst_save": (("chart_of_accounts",), E),
    # 3.6: GST rate tareekh se = Tax rates wali permission
    "tally.gst_rates_list": (("tax_rates",), None), "tally.gst_rates_item": (("tax_rates",), None),
    "tally.gst_rate_save": (("tax_rates",), E), "tally.gst_rate_remove": (("tax_rates",), E),
    # 3.7: HSN code -> GST rate list = wahi Tax rates permission
    "tally.hsn_list": (("tax_rates",), None), "tally.hsn_item": (("tax_rates",), None), "tally.hsn_new": (("tax_rates",), E),
    "tally.hsn_create": (("tax_rates",), E), "tally.hsn_update": (("tax_rates",), E), "tally.hsn_remove": (("tax_rates",), E),
    # GSTR-1: dekhna = Accounts reports View; "Mark as Filed" = GST Details jaisa Edit
    "tally.r_gstr1": (("accounts_reports",), None), "tally.r_gstr1_section": (("accounts_reports",), None), "tally.r_gstr1_hsn": (("accounts_reports",), None), "tally.r_gstr1_documents": (("accounts_reports",), None),
    "tally.r_gstr1_export": (("accounts_reports",), None),
    "tally.gstr1_filed": (("chart_of_accounts",), E),
    # 4.1: GSTR-3B = GSTR-1 jaisi permission
    "tally.r_gstr3b": (("accounts_reports",), None), "tally.r_gstr3b_section": (("accounts_reports",), None),
    "tally.gstr3b_filed": (("chart_of_accounts",), E),
    # 4.2: GSTR-2B: dekhna = Accounts reports View; file upload / hatana = "Mark as Filed" jaisa Edit
    "tally.r_gstr2b": (("accounts_reports",), None), "tally.r_gstr2b_rows": (("accounts_reports",), None),
    "tally.gstr2b_upload": (("chart_of_accounts",), E), "tally.gstr2b_remove": (("chart_of_accounts",), E),
    # 4.3: saal ki GST report
    "tally.r_gst_annual": (("accounts_reports",), None), "tally.r_gst_annual_hsn": (("accounts_reports",), None),
    "tally.r_gst_annual_export": (("accounts_reports",), None),
    # Tally voucher entry (T4): form kholna (GET) bhi naya / badalne ka kaam -> Vouchers ka Edit
    # 7.1: Vouchers menu me Sales / Purchase / Credit / Debit bhi hain, isliye inme se kisi ek ka Edit kaafi (har screen ka apna check alag)
    "tally.voucher_menu": (("vouchers", "invoices", "purchase_invoices", "sales_returns", "purchase_returns"), E),
    # 7.1: Gateway ke andar wale menu - sirf links dikhate hain, jis page ki permission ho wahi line aati hai
    "tally.more_reports": (("accounts_reports", "receivables", "payables", "quotations", "purchase_orders", "production_output", "dispatch"), None),
    "tally.statements": (("receivables", "payables", "accounts_reports"), None),
    "tally.inventory_books": (("production_output", "accounts_reports", "quotations", "purchase_orders", "dispatch"), None),
    "tally.statutory_reports": (("accounts_reports",), None), "tally.banking": (("accounts_reports",), None),
    "tally.voucher_new": (("vouchers",), E), "tally.voucher_alter": (("vouchers",), E),
    "tally.voucher_create": (("vouchers",), E), "tally.voucher_bills": (("vouchers",), E), "tally.voucher_narration": (("vouchers",), E),
    # T6: Sales voucher (Invoices ka Edit) aur Credit note (Sales returns ka Edit)
    "tally.sales_new": (("invoices",), E), "tally.sales_preview": (("invoices",), E), "tally.sales_create": (("invoices",), E), "tally.sales_approve": (("invoices",), E),
    "tally.sales_cancel": (("invoices",), E), "tally.sales_waiting": (("invoices",), None),
    "tally.einvoice": (("invoices",), E), "tally.einvoice_save": (("invoices",), E),          # 6.5: bill par IRN / QR
    "tally.purchase_new": (("purchase_invoices",), E), "tally.purchase_preview": (("purchase_invoices",), E), "tally.purchase_create": (("purchase_invoices",), E), "tally.purchase_cancel": (("purchase_invoices",), E),
    "tally.debit_new": (("purchase_returns",), E), "tally.debit_preview": (("purchase_returns",), E), "tally.debit_create": (("purchase_returns",), E), "tally.debit_cancel": (("purchase_returns",), E),
    # Store ki return requests: jiske paas credit ya debit note ka haq ho (route ke andar kind ke hisaab se dobara check)
    "tally.returns_list": (("sales_returns", "purchase_returns"), None), "tally.returns_reject": (("sales_returns", "purchase_returns"), E),
    "tally.credit_new": (("sales_returns",), E), "tally.credit_preview": (("sales_returns",), E), "tally.credit_create": (("sales_returns",), E), "tally.credit_cancel": (("sales_returns",), E), "tally.voucher_alter_save": (("vouchers",), E), "tally.voucher_cancel": (("vouchers",), E), "tally.voucher_delete": (("vouchers",), E),
    # Tally reports (T5): Accounts reports View
    "tally.r_stockjournal": (("production_output", "accounts_reports"), None), "tally.r_stockjournal_view": (("production_output", "accounts_reports"), None),
    "tally.r_branches": (("accounts_reports",), None),         # 8.4
    "tally.r_cash_flow": (("accounts_reports",), None),        # 8.5
    "tally.r_cash_flow_summary": (("accounts_reports",), None),
    "tally.r_funds_flow": (("accounts_reports",), None),
    "tally.r_ratios": (("accounts_reports",), None),           # 8.5
    "tally.r_daybook": (("accounts_reports",), None),"tally.r_trial_balance": (("accounts_reports",), None), "tally.r_group": (("accounts_reports",), None),
    "tally.r_ledger": (("accounts_reports",), None), "tally.r_ledger_pick": (("accounts_reports",), None), "tally.goto_ledgers": (("accounts_reports",), None), "tally.r_cashbook": (("accounts_reports",), None), "tally.r_cheques": (("accounts_reports",), None),
    # 8.2: CA ko Tally file (sirf padhna) = Accounts reports View
    # 8.3: Entry verify = Vouchers ka Edit (jo accountant voucher bhar / badal sakta hai)
    "tally.voucher_verify": (("vouchers",), E), "tally.voucher_unverify": (("vouchers",), E),
    "tally.export_tally": (("accounts_reports",), None), "tally.export_tally_file": (("accounts_reports",), None),
    "tally.r_ledger_monthly": (("accounts_reports",), None), "tally.r_ledger_bills": (("accounts_reports",), None), "tally.account_books": (("accounts_reports",), None),
    # 5.5: Stock Summary me value dikhti hai, isliye Stock valuation ya Accounts reports ka View
    "tally.r_stock": (("valuation", "accounts_reports"), None), "tally.r_stock_group": (("valuation", "accounts_reports"), None),
    "tally.r_stock_monthly": (("valuation", "accounts_reports"), None), "tally.r_stock_item": (("valuation", "accounts_reports"), None),
    "tally.r_stock_vouchers": (("valuation", "accounts_reports"), None),
    # 5.8: Tally view ke order screens = wahi permission jo ERP ke PO / Quotation page ki hai
    "tally.r_purchase_orders": (("purchase_orders",), None), "tally.r_purchase_order": (("purchase_orders",), None),
    "tally.r_quotations": (("quotations",), None), "tally.r_quotation": (("quotations",), None),
    # 5.6: F7 ka margin sirf Profit ke View wale ko (page par Stock Summary ka haq bhi jaancha jaata hai)
    "tally.r_stock_profit": (("profit",), None), "tally.r_stock_profit_group": (("profit",), None), "tally.r_stock_profit_item": (("profit",), None),
    "tally.r_receivables": (("receivables",), None), "tally.r_receivable_party": (("receivables",), None),
    "tally.r_payables": (("payables",), None), "tally.r_payable_party": (("payables",), None), "tally.voucher_view": (("vouchers",), None), "tally.r_profit_loss": (("accounts_reports",), None), "tally.r_balance_sheet": (("accounts_reports",), None),
    # Branch add warehouse form ke andar se
    "warehouses.warehouses_branches_add": (("warehouses",), E),
}

# Ek endpoint kai page se chalta hai (dusre page ka button isko POST karta hai). Inme se kisi ek par level chahiye.
MULTI = {
    # Move / Release / Start / Reschedule ke buttons sirf Production planning page par hain -> sirf planning ka Edit (audit 23 Nov:
    # order-entry clerk (sirf production_orders Edit) queue badal / start nahi kar sakta). Cancel dono page par hai.
    "production_orders.production_orders_move": (("production_planning",), E),
    "production_orders.production_orders_release": (("production_planning",), E),
    "production_orders.production_orders_start": (("production_planning",), E),
    "production_orders.production_orders_cancel": (("production_orders", "production_planning"), E),
    "production_orders.production_orders_reschedule": (("production_planning",), E),
    "material_issues.material_writeoff_add": (("material_issues", "production_output"), E),
}

PARTY_ENDPOINTS = {
    "party_documents.party_documents_list", "party_documents.party_documents_add",
    "party_documents.party_documents_delete", "party_documents.party_documents_file",
}
PARTY_KEY = {"vendor": "vendors", "customer": "customers"}


def resolve(endpoint, method):
    # (endpoint, HTTP method) -> Rule, ya None (= map me nahi = deny)
    if endpoint is None:
        return None
    mutating = method not in ("GET", "HEAD", "OPTIONS")
    if endpoint in PUBLIC:
        return Rule("public", (), 0, False)
    if endpoint in LOGIN_ONLY:
        return Rule("login", (), 0, False)
    blueprint = endpoint.split(".")[0] if "." in endpoint else endpoint
    json_flag = endpoint in JSON_ENDPOINTS
    if blueprint in DEVELOPER_ONLY_BLUEPRINTS:
        return Rule("developer", (), 0, endpoint in ("tour.tour_info", "tour.tour_order_id") or mutating)
    if endpoint in PARTY_ENDPOINTS:
        return Rule("party", ("vendors", "customers"), E if mutating else V, json_flag)
    if endpoint in MULTI:
        keys, level = MULTI[endpoint]
        return Rule("page", keys, level, json_flag)
    if endpoint in OVERRIDES:
        keys, level = OVERRIDES[endpoint]
        return Rule("page", keys, level if level is not None else (E if mutating else V), json_flag)
    if blueprint in BLUEPRINT_PAGE:
        return Rule("page", (BLUEPRINT_PAGE[blueprint],), E if mutating else V, json_flag)
    from app.auth import admin_map           # Administration pages (users / roles / admin_access / audit_log)
    return admin_map.resolve(endpoint, mutating)
