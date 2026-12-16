# 7.1: Gateway ke andar wale menu (Display More Reports, Account Books, Banking ...) - asli TallyPrime jaisa.
# Kis menu me kya hai wo app/tally/routes.py ki lists me likha hai; yahan sirf page banta hai. Har line par user ki permission lagti hai.
from flask import render_template, url_for

from app.tally.routes import (ACCOUNT_BOOKS, BANKING, INVENTORY_BOOKS, MORE_REPORTS, STATEMENTS, STATUTORY_REPORTS,
                              allowed, menu_items, shell_config, tally_bp)


def _show(title, entries, parent="tally.gateway"):
    back = url_for(parent) if allowed(parent) else url_for("tally.gateway")      # Esc = ek level peeche
    return render_template("tally_menu.html", title=title, items=menu_items(entries), back=back, config=shell_config(back=back))


@tally_bp.route("/tally/more-reports")
def more_reports():
    return _show("Display More Reports", MORE_REPORTS)


@tally_bp.route("/tally/account_books")
def account_books():
    return _show("Account Books", ACCOUNT_BOOKS, "tally.more_reports")


@tally_bp.route("/tally/statements")
def statements():
    return _show("Statements of Accounts", STATEMENTS, "tally.more_reports")


@tally_bp.route("/tally/inventory-books")
def inventory_books():
    return _show("Inventory Books", INVENTORY_BOOKS, "tally.more_reports")


@tally_bp.route("/tally/statutory-reports")
def statutory_reports():
    return _show("Statutory Reports", STATUTORY_REPORTS, "tally.more_reports")


@tally_bp.route("/tally/banking")
def banking():
    return _show("Banking", BANKING)
