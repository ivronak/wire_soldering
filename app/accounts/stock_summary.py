# 5.5: Tally jaisa Stock Summary ka hisaab. Raw material (stock_movements), Finished goods / Scrap (fg_movements) aur
# Review (Hold) me pada maal (review_stock_items) ek saath. Sirf padhta hai, kuch save nahi karta. Screens: app/tally/stock.py
from datetime import timedelta
from types import SimpleNamespace

from app.extensions import db
from app.inventory.money import q2, q4
from app.models import FGBatch, FGMovement, RawMaterial, ReviewStockItem, StockLot, StockMovement

# Ek godown se doosre me jaana (QC, issue, return, transfer): company ke kul stock par koi asar nahi, isliye yahan nahi ginte
INTERNAL = ("QC_OUT", "QC_IN", "ISSUE_OUT", "ISSUE_IN", "MRET_OUT", "MRET_IN", "TRANSFER_OUT", "TRANSFER_IN")

# Tally ke "Stock Group" ki jagah hamari category; ye chaar kism, isi kram me
KINDS = {"rm": "Raw material", "fg": "Finished goods", "rv": "Review stock (on hold)", "sc": "Scrap"}

LABELS = {
    "GRN_RECEIPT": "Goods received", "OPENING": "Opening stock", "OWN_IN": "Made in house", "REVALUE": "Valued at bill rate",
    "PURCHASE_RETURN": "Returned to vendor", "CONSUME": "Used in production", "PACK_OUT": "Used as dispatch box",
    "ADJUST_IN": "Stock adjustment", "ADJUST_OUT": "Stock adjustment", "OUTPUT_IN": "Production output", "DISPATCH": "Dispatched",
    "SALES_RETURN": "Returned by customer", "REVIEW_OK": "Approved from review stock", "REVIEW_DIVERT": "Diverted from review stock",
    "REVIEW_DIVERT_SCRAP": "Trim from diverting", "REVIEW_RECYCLE": "Sent for re-melt", "MELT_REUSE": "Re-melted",
    "HOLD_IN": "Put on hold for review", "HOLD_APPROVE": "Approved to finished goods", "HOLD_DIVERT": "Diverted to another product",
    "HOLD_RECYCLE": "Sent for re-melt",
}


def _hold_rows(date_to):
    # Review (Hold) ka maal FG movement me tab aata hai jab Approve / Divert ho; tab tak yahan se ginte hain,
    # warna itni qty aur value stock se gayab dikhti. Value = output ki per-unit cost x qty (Approve jaisa hi).
    for item in ReviewStockItem.query.filter(ReviewStockItem.status != "Cancelled").all():
        cost = item.production_output.unit_cost or 0
        rows = [(item.id, item.production_output.output_date, "HOLD_IN", item.qty)]
        for action in item.actions:      # acted_at UTC me hai, +5:30 = India ki tareekh
            rows.append((10 ** 9 + action.id, (action.acted_at + timedelta(hours=5, minutes=30)).date(), "HOLD_" + action.action_type, -action.qty))
        for row_id, day, movement_type, qty in rows:
            if day <= date_to:
                yield item, SimpleNamespace(id=row_id, movement_date=day, movement_type=movement_type, qty=qty, value=q2(cost * qty),
                                            ref_no=item.review_no, reverses_movement_id=None)


def stock_book(date_to):
    """date_to tak ka poora stock. Return (items, moves).
    items: {key: {key, name, unit, group, group_name}} — key = (kism, item id, unit); alag unit ka qty kabhi nahi judta.
    moves: har asli aana / jaana: {key, date, inward, qty, value, what, ref_no, cancelled}. Cancel wali row usi taraf minus hoti hai."""
    items, moves = {}, []

    def add(kind, item_id, unit, name, group_id, group_name, row):
        key = (kind, item_id, unit)
        if key not in items:
            items[key] = {"key": key, "name": name, "unit": unit, "group": (kind, group_id), "group_name": group_name}
        original = -row.qty if row.reverses_movement_id else row.qty
        inward = row.movement_type == "REVALUE" or original > 0      # REVALUE: qty 0, sirf value ka farak (kharid ka rate)
        sign = 1 if inward else -1
        moves.append({"key": key, "date": row.movement_date, "id": row.id, "inward": inward, "qty": sign * row.qty, "value": sign * row.value,
                      "what": LABELS.get(row.movement_type, row.movement_type), "ref_no": row.ref_no, "cancelled": bool(row.reverses_movement_id)})

    materials = {m.id: m for m in RawMaterial.query.all()}
    lot_units = {lot.id: lot.unit_code for lot in StockLot.query.all()}
    for row in StockMovement.query.filter(StockMovement.movement_date <= date_to, StockMovement.movement_type.notin_(INTERNAL)).all():
        material = materials[row.raw_material_id]
        add("rm", material.id, lot_units.get(row.lot_id, ""), material.name, material.category_id, material.category.name, row)

    query = db.session.query(FGMovement, FGBatch).join(FGBatch, FGBatch.id == FGMovement.batch_id).filter(FGMovement.movement_date <= date_to)
    for row, batch in query.all():
        product = batch.product
        if batch.kind == "SCRAP":          # scrap hamesha KG me
            add("sc", product.id, "KG", product.name, 0, "Scrap", row)
        else:
            add("fg", product.id, batch.unit_code, product.name, product.category_id, product.category.name, row)
    for hold, row in _hold_rows(date_to):
        add("rv", hold.product_id, hold.unit_code, hold.product.name, 0, KINDS["rv"], row)
    moves.sort(key=lambda m: (m["date"], m["id"]))
    return items, moves


def totals(moves):
    """Kai movements ka jod: in_qty, in_value, out_qty, out_value, qty (closing), value (closing)."""
    in_qty = q4(sum(m["qty"] for m in moves if m["inward"]))
    in_value = q2(sum(m["value"] for m in moves if m["inward"]))
    out_qty = q4(sum(m["qty"] for m in moves if not m["inward"]))
    out_value = q2(sum(m["value"] for m in moves if not m["inward"]))
    return {"in_qty": in_qty, "in_value": in_value, "out_qty": out_qty, "out_value": out_value,
            "qty": q4(in_qty - out_qty), "value": q2(in_value - out_value)}


def monthly(moves, date_from, date_to):
    """Item Monthly Summary. Return (opening, rows, period): opening = date_from se pehle ka jod, har mahine ki row me
    totals() ke saath us mahine ke aakhir ka closing_qty / closing_value."""
    opening = totals([m for m in moves if m["date"] < date_from])
    rows, qty, value, month_start = [], opening["qty"], opening["value"], date_from.replace(day=1)
    while month_start <= date_to:
        next_start = (month_start + timedelta(days=32)).replace(day=1)
        first, last = max(month_start, date_from), min(next_start - timedelta(days=1), date_to)
        row = totals([m for m in moves if first <= m["date"] <= last])
        qty, value = q4(qty + row["qty"]), q2(value + row["value"])
        row.update({"label": month_start.strftime("%B %Y"), "from": first, "to": last, "closing_qty": qty, "closing_value": value})
        rows.append(row)
        month_start = next_start
    return opening, rows, totals([m for m in moves if date_from <= m["date"] <= date_to])
