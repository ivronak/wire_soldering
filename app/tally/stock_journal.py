# 2.8: Tally view ka Stock Journal aur wastage (SIRF dekhne ke liye). Har Posted Production Output = ek Stock Journal:
# Source (Consumption) = production me use hua raw material, Destination (Production) = bana maal / review / scrap, saath me process loss.
# Yahan kuch save ya badalta nahi; entry ERP ke Production Output me hi hoti hai, hisaab stock_movements / fg_movements se padha jaata hai.
from flask import render_template

from app.accounts import tally_reports as TR
from app.extensions import db
from app.models import FGMovement, ProductionOutput, StockMovement
from app.tally.reports import _ctx, _period
from app.tally.routes import tally_bp


def _rupees(amount):
    # Report ka inr paise me leta hai, yahan sab rupaye me hai
    return TR.inr(round((amount or 0) * 100), True)


def _unit(output):
    product = output.production_order.product
    return product.base_unit.code if product and product.base_unit else ""


def _output_summary(output):
    # Sab qty order ki unit me. Wastage = scrap + process loss (10 kg me 9 kg maal, 1 kg waste = 10%)
    made = (output.good_qty or 0) + (output.review_qty or 0) + (output.rework_qty or 0)
    waste = (output.scrap_qty or 0) + (output.loss_qty or 0)
    total = made + waste
    return {"unit": _unit(output), "good": output.good_qty or 0, "review": output.review_qty or 0, "rework": output.rework_qty or 0,
            "scrap": output.scrap_qty or 0, "loss": output.loss_qty or 0, "waste": round(waste, 4),
            "waste_pct": round(waste * 100 / total, 2) if total else 0}


def _original(model, ref_type, output_id, movement_type):
    # Sirf asli rows (cancel ki ulti rows nahi)
    return (model.query.filter(model.ref_type == ref_type, model.ref_id == output_id, model.movement_type == movement_type,
                               model.reverses_movement_id.is_(None)).order_by(model.id).all())


def _source_rows(output):
    # Laga hua material: ek material + godown ki ek line (kai lot ho to jod kar)
    rows = {}
    for move in _original(StockMovement, "OUTPUT", output.id, "CONSUME"):
        material = move.raw_material
        row = rows.setdefault((move.raw_material_id, move.warehouse_id),
                              {"item": material.name, "godown": move.warehouse.name, "unit": material.base_unit.code if material.base_unit else "", "qty": 0, "value": 0})
        row["qty"] += -move.qty
        row["value"] += -move.value
    return list(rows.values())


def _destination_rows(output):
    product = output.production_order.product
    name, unit, rows = product.name if product else "", _unit(output), []
    good_value = 0.0
    # Good maal FG godown me, ya in-house product (jaise Flux) ho to raw material store me
    fg = _original(FGMovement, "OUTPUT", output.id, "OUTPUT_IN")
    for move in [m for m in fg if m.batch.kind == "FG"]:
        rows.append({"item": name, "note": "Batch %s" % move.batch.batch_no, "godown": move.warehouse.name, "unit": unit, "qty": move.qty, "value": move.value})
        good_value += move.value
    for move in _original(StockMovement, "OWNMADE", output.id, "OWN_IN"):
        rows.append({"item": move.raw_material.name, "note": "Batch %s" % output.batch_no, "godown": move.warehouse.name, "unit": unit, "qty": move.qty, "value": move.value})
        good_value += move.value
    if (output.review_qty or 0) > 0:
        rows.append({"item": name, "note": "On hold for review", "godown": "Review stock", "unit": unit, "qty": output.review_qty,
                     "value": (output.total_value or 0) - good_value})
    for move in [m for m in fg if m.batch.kind == "SCRAP"]:
        rows.append({"item": "Scrap of %s" % name, "note": "Batch %s" % move.batch.batch_no, "godown": move.warehouse.name, "unit": unit, "qty": move.qty, "value": move.value})
    return rows


@tally_bp.route("/tally/r/stockjournal")
def r_stockjournal():
    today, date_from, date_to = _period()
    outputs = (ProductionOutput.query.filter(ProductionOutput.status == "Posted", ProductionOutput.is_deleted == False,      # noqa: E712
                                             ProductionOutput.output_date >= date_from, ProductionOutput.output_date <= date_to)
               .order_by(ProductionOutput.output_date, ProductionOutput.id).all())
    rows = [{"output": o, "product": o.production_order.product.name if o.production_order.product else "", "sum": _output_summary(o)} for o in outputs]
    return render_template("tally_r_stockjournal.html", rows=rows, total=sum(o.total_value or 0 for o in outputs), rs=_rupees,
                           **_ctx("Stock Journal", date_from, date_to, today))


@tally_bp.route("/tally/r/stockjournal/<int:output_id>")
def r_stockjournal_view(output_id):
    today, date_from, date_to = _period()
    output = db.get_or_404(ProductionOutput, output_id)
    source, destination = _source_rows(output), _destination_rows(output)
    return render_template("tally_r_stockjournal_view.html", output=output, source=source, destination=destination, sum=_output_summary(output),
                           source_total=sum(r["value"] for r in source), destination_total=sum(r["value"] for r in destination), rs=_rupees,
                           **_ctx("Stock Journal", date_from, date_to, today))
