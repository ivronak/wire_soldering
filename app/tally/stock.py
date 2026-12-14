# 5.5: Tally jaisa Stock Summary — Stock group -> Item -> Monthly Summary -> us mahine ke vouchers. Sirf dekhne ke liye.
# Hisaab app/accounts/stock_summary.py me; period (F2 / Alt+F2) baaki reports jaisa. Permission: Stock valuation ya Accounts reports.
# 5.6: F7 = Show Profit (bikri, consumption, gross profit, %). Iske liye upar se Profit permission bhi chahiye.
from flask import abort, render_template, request, url_for

from app.accounts import stock_summary as SS
from app.accounts import tally_reports as TR
from app.accounts.autopost import SRC_INVOICE, SRC_RETURN, _live_voucher
from app.inventory.money import q2, q4
from app.models import Ledger
from app.tally.reports import _ctx, _period, _q, _voucher_url
from app.tally.routes import allowed, tally_bp


def _money(value):
    # Rupee -> "1,23,456.00"; zero khaali (Tally jaisa)
    return TR.inr(int(round(value * 100)), True)


def _qty(value, unit):
    # "1,234.5 KG": rakam jaisa comma, decimal sirf jitne hain; zero khaali
    value = q4(value)
    if not value or not unit:
        return ""
    whole, _dot, frac = ("%.4f" % abs(value)).partition(".")
    text = TR.inr(int(whole) * 100 or 0)[:-3] if int(whole) else "0"
    frac = frac.rstrip("0")
    return "%s%s%s %s" % ("-" if value < 0 else "", text, "." + frac if frac else "", unit)


def _rate(value, qty):
    return TR.inr(int(round(value / qty * 100))) if qty > 0 and value else ""


def _line(name, moves, units, url, note=""):
    # Summary ki ek line; units alag hon to qty / rate khaali (sirf value)
    t = SS.totals(moves)
    unit = units.pop() if len(units) == 1 else ""
    return {"name": name, "note": note, "url": url, "qty": _qty(t["qty"], unit), "rate": _rate(t["value"], t["qty"]) if unit else "",
            "value": _money(t["value"]), "amount": t["value"]}


def _by_item(moves):
    out = {}
    for move in moves:
        out.setdefault(move["key"], []).append(move)
    return out


def _item_url(item, **extra):
    kind, item_id, unit = item["key"]
    return url_for("tally.r_stock_item", kind=kind, item_id=item_id, unit=unit, **extra, **_q())


def _groups(items, by_item):
    # [(group key, group name, [item keys])] — raw material, finished goods, scrap; har ek ke andar naam se
    groups = {}
    for key in by_item:
        item = items[key]
        groups.setdefault((item["group"], item["group_name"]), []).append(key)
    order = list(SS.KINDS)
    out = sorted(groups.items(), key=lambda g: (order.index(g[0][0][0]), g[0][1].lower()))
    return [(group, name, sorted(keys, key=lambda k: items[k]["name"].lower())) for (group, name), keys in out]


def _page(title, date_to, today, **extra):
    return render_template("tally_r_stock.html", money=_money, **_ctx(title, date_to, date_to, today, single=True), **extra)


def _can_profit():
    # Margin sirf Profit permission wale ko; closing stock ki value bhi dikhti hai isliye Stock Summary ka haq bhi chahiye
    return allowed("tally.r_stock_profit") and allowed("tally.r_stock")


@tally_bp.route("/tally/r/stock")
def r_stock():
    today, _from, date_to = _period()
    items, moves = SS.stock_book(date_to)
    by_item = _by_item(moves)
    view = "items" if request.args.get("view") == "items" else "groups"
    lines, picks = [], []
    for group, name, keys in _groups(items, by_item):
        url = url_for("tally.r_stock_group", kind=group[0], group_id=group[1], **_q())
        note = "" if name == SS.KINDS[group[0]] else SS.KINDS[group[0]]
        picks.append({"label": name, "right": note, "url": url})
        nonzero = [k for k in keys if q4(SS.totals(by_item[k])["qty"])]
        line = _line(name, [m for k in keys for m in by_item[k]], {items[k]["unit"] for k in nonzero}, url, note)
        if view == "groups":
            lines.append(line)
        else:                       # F5: sab item, apne group ke naam ke neeche
            lines.append(dict(line, heading=True, qty="", rate=""))
            lines += [_line(items[k]["name"], by_item[k], {items[k]["unit"]}, _item_url(items[k])) for k in keys]
    total = q2(sum(SS.totals(v)["value"] for v in by_item.values()))

    # Books (Stock-in-hand ledger) se farak ho to neeche bata do, taaki Balance Sheet se milan me confusion na ho
    ledger = Ledger.query.filter_by(system_key="stock_in_hand").first()
    books = TR.ledger_balances(date_to).get(ledger.id, 0) if ledger else 0
    books_note = TR.dr_cr(books) if abs(books - int(round(total * 100))) > 0 else ""
    profit_url = url_for("tally.r_stock_profit", view="items" if view == "items" else None, **_q()) if _can_profit() else None
    return _page("Stock Summary", date_to, today, view=view, lines=lines, total=total, books_note=books_note, picks=picks, group=None,
                 profit_url=profit_url)


@tally_bp.route("/tally/r/stock/group/<kind>/<int:group_id>")
def r_stock_group(kind, group_id):
    today, _from, date_to = _period()
    items, moves = SS.stock_book(date_to)
    by_item = _by_item(moves)
    keys = sorted((k for k in by_item if items[k]["group"] == (kind, group_id)), key=lambda k: items[k]["name"].lower())
    if not keys:
        abort(404)
    lines = [_line(items[k]["name"], by_item[k], {items[k]["unit"]}, _item_url(items[k])) for k in keys]
    total = q2(sum(SS.totals(by_item[k])["value"] for k in keys))
    profit_url = url_for("tally.r_stock_profit_group", kind=kind, group_id=group_id, **_q()) if _can_profit() else None
    return _page("Stock Group Summary", date_to, today, view="group", lines=lines, total=total, books_note="", picks=[], group=items[keys[0]]["group_name"],
                 profit_url=profit_url)


# ---------------- 5.6: F7 = Show Profit ----------------

def _perc(profit, value):
    return "%.2f %%" % (profit / value * 100) if value > 0.004 else ""


def _sums(sales):
    value = q2(sum(s["value"] for s in sales))
    cost = q2(sum(s["cost"] for s in sales))
    return q4(sum(s["qty"] for s in sales)), value, cost, q2(value - cost)


def _profit_line(name, moves, sales, units, url, note=""):
    # F7 ki ek line: Outwards (qty, rate, value), Consumption, Gross Profit, Perc % aur Closing
    line = _line(name, moves, units, url, note)
    qty, value, cost, profit = _sums(sales)
    sold_units = {s["unit"] for s in sales}
    unit = sold_units.pop() if len(sold_units) == 1 else ""
    line.update({"out_qty": _qty(qty, unit), "out_rate": _rate(value, qty) if unit else "", "out_value": _money(value), "cost": _money(cost),
                 "profit": _money(profit) or ("0.00" if sales else ""), "perc": _perc(profit, value)})
    return line


def _profit_book():
    # Stock (closing ke liye) + period ki bikri, dono item-wise
    today, date_from, date_to = _period()
    items, moves = SS.stock_book(date_to)
    sales = SS.sale_rows(date_from, date_to)
    for sale in sales:
        items.setdefault(sale["key"], {k: sale[k] for k in ("key", "name", "unit", "group", "group_name")})
    by_item, sold = _by_item(moves), _by_item(sales)
    for key in sold:
        by_item.setdefault(key, [])
    return today, date_from, date_to, items, by_item, sold


def _item_line(items, by_item, sold, key):
    # Bika hua item = uske bill (profit ke saath); na bika = uska month-wise stock
    url = url_for("tally.r_stock_profit_item" if key in sold else "tally.r_stock_item", kind=key[0], item_id=key[1], unit=key[2], **_q())
    return _profit_line(items[key]["name"], by_item[key], sold.get(key, []), {items[key]["unit"]}, url)


def _profit_page(title, date_from, date_to, today, sales, closing, view, lines, **extra):
    qty, value, cost, profit = _sums(sales)
    total = {"value": _money(value) or "0.00", "cost": _money(cost) or "0.00", "profit": _money(profit) or "0.00", "perc": _perc(profit, value),
             "closing": _money(closing) or "0.00"}
    return render_template("tally_r_stock_profit.html", view=view, lines=lines, total=total, **_ctx(title, date_from, date_to, today), **extra)


@tally_bp.route("/tally/r/stock/profit")
def r_stock_profit():
    if not _can_profit():
        abort(403)
    today, date_from, date_to, items, by_item, sold = _profit_book()
    view = "items" if request.args.get("view") == "items" else "groups"
    lines, picks = [], []
    for group, name, keys in _groups(items, by_item):
        url = url_for("tally.r_stock_profit_group", kind=group[0], group_id=group[1], **_q())
        note = "" if name == SS.KINDS[group[0]] else SS.KINDS[group[0]]
        picks.append({"label": name, "right": note, "url": url})
        units = {items[k]["unit"] for k in keys if q4(SS.totals(by_item[k])["qty"])}
        line = _profit_line(name, [m for k in keys for m in by_item[k]], [s for k in keys for s in sold.get(k, [])], units, url, note)
        if view == "groups":
            lines.append(line)
        else:
            lines.append(dict(line, heading=True, qty="", rate="", out_qty="", out_rate=""))
            lines += [_item_line(items, by_item, sold, k) for k in keys]
    closing = q2(sum(SS.totals(v)["value"] for v in by_item.values()))
    return _profit_page("Stock Summary", date_from, date_to, today, [s for rows in sold.values() for s in rows], closing, view, lines,
                        picks=picks, group=None, plain_url=url_for("tally.r_stock", view="items" if view == "items" else None, **_q()))


@tally_bp.route("/tally/r/stock/profit/group/<kind>/<int:group_id>")
def r_stock_profit_group(kind, group_id):
    if not _can_profit():
        abort(403)
    today, date_from, date_to, items, by_item, sold = _profit_book()
    keys = sorted((k for k in by_item if items[k]["group"] == (kind, group_id)), key=lambda k: items[k]["name"].lower())
    if not keys:
        abort(404)
    lines = [_item_line(items, by_item, sold, k) for k in keys]
    closing = q2(sum(SS.totals(by_item[k])["value"] for k in keys))
    return _profit_page("Stock Group Summary", date_from, date_to, today, [s for k in keys for s in sold.get(k, [])], closing, "group", lines,
                        picks=[], group=items[keys[0]]["group_name"], plain_url=url_for("tally.r_stock_group", kind=kind, group_id=group_id, **_q()))


@tally_bp.route("/tally/r/stock/profit/item/<kind>/<int:item_id>")
def r_stock_profit_item(kind, item_id):
    # Ek item ke bill / credit note, har ek par kitna kamaya
    if not _can_profit():
        abort(403)
    today, date_from, date_to = _period()
    key = (kind, item_id, request.args.get("unit", ""))
    sales = [s for s in SS.sale_rows(date_from, date_to) if s["key"] == key]
    if not sales:
        abort(404)
    sources = {"invoice": SRC_INVOICE, "return": SRC_RETURN}
    rows = []
    for sale in sales:
        voucher = _live_voucher(sources[sale["source"]], sale["source_id"])
        profit = q2(sale["value"] - sale["cost"])
        rows.append({"date": sale["date"], "party": sale["party"], "ref_no": sale["ref_no"], "credit": sale["source"] == "return",
                     "url": _voucher_url(voucher) if voucher else None, "qty": _qty(sale["qty"], sale["unit"]),
                     "rate": _rate(abs(sale["value"]), abs(sale["qty"])), "value": _money(sale["value"]), "cost": _money(sale["cost"]),
                     "profit": _money(profit) or "0.00", "perc": _perc(profit, sale["value"])})
    qty, value, cost, profit = _sums(sales)
    total = {"qty": _qty(qty, key[2]), "rate": _rate(value, qty), "value": _money(value) or "0.00", "cost": _money(cost) or "0.00",
             "profit": _money(profit) or "0.00", "perc": _perc(profit, value)}
    return render_template("tally_r_stock_profit_item.html", item=sales[0], rows=rows, total=total,
                           **_ctx("Stock Item Profit", date_from, date_to, today))


def _item_moves(kind, item_id, date_to):
    unit = request.args.get("unit", "")
    items, moves = SS.stock_book(date_to)
    key = (kind, item_id, unit)
    if key not in items:
        abort(404)
    return items[key], [m for m in moves if m["key"] == key]


def _monthly_page(title, item, moves, date_from, date_to, today):
    opening, rows, period = SS.monthly(moves, date_from, date_to)
    closing = rows[-1] if rows else {"closing_qty": opening["qty"], "closing_value": opening["value"]}
    for row in rows:        # mahine par Enter = us mahine ke vouchers (sirf ek item ke liye)
        row["url"] = url_for("tally.r_stock_vouchers", kind=item["key"][0], item_id=item["key"][1], unit=item["unit"],
                             **{"from": row["from"].isoformat(), "to": row["to"].isoformat()}) if item else None
    return render_template("tally_r_stock_monthly.html", item=item, opening=opening, rows=rows, period_total=period, closing=closing,
                           money=_money, qty=_qty, unit=item["unit"] if item else "", **_ctx(title, date_from, date_to, today))


@tally_bp.route("/tally/r/stock/monthly")
def r_stock_monthly():
    today, date_from, date_to = _period()
    _items, moves = SS.stock_book(date_to)
    return _monthly_page("Stock Monthly Summary", None, moves, date_from, date_to, today)


@tally_bp.route("/tally/r/stock/item/<kind>/<int:item_id>")
def r_stock_item(kind, item_id):
    today, date_from, date_to = _period()
    item, moves = _item_moves(kind, item_id, date_to)
    return _monthly_page("Stock Item Monthly Summary", item, moves, date_from, date_to, today)


@tally_bp.route("/tally/r/stock/item/<kind>/<int:item_id>/vouchers")
def r_stock_vouchers(kind, item_id):
    today, date_from, date_to = _period()
    item, moves = _item_moves(kind, item_id, date_to)
    opening = SS.totals([m for m in moves if m["date"] < date_from])
    rows, qty, value = [], opening["qty"], opening["value"]
    for move in moves:
        if move["date"] < date_from:
            continue
        sign = 1 if move["inward"] else -1
        qty, value = q4(qty + sign * move["qty"]), q2(value + sign * move["value"])
        rows.append(dict(move, closing_qty=qty, closing_value=value))
    period = SS.totals([m for m in moves if m["date"] >= date_from])
    return render_template("tally_r_stock_vouchers.html", item=item, opening=opening, rows=rows, period_total=period, closing_qty=qty, closing_value=value,
                           money=_money, qty=_qty, unit=item["unit"], **_ctx("Stock Item Vouchers", date_from, date_to, today))
