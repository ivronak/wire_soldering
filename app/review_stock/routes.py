# Point 3 (client meeting 3): Review Stock — output recording par Hold/Review me gaya maal yahan dikhta hai
# (order-wise, kul KG aur pieces). Yahan se 3 raste: (1) Re-check OK -> FG stock, (2) Chhote spool me divert -> FG stock,
# (3) Melting me re-cycle -> Scrap yard.
from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.auth import service as auth_service
from app.extensions import db
from app.inventory.money import q2, q4
from app.models import (
    FGBatch, FGMovement, Product, Rack, ReviewStockAction, ReviewStockItem, Warehouse,
)
from app.production_orders.scheduler import today_ist

review_stock_bp = Blueprint("review_stock", __name__, template_folder="templates")


def _next_batch_no(base_batch, suffix):
    """Unique FG/SCRAP batch number banao (e.g. BATCH-...-OK1) bina collision ke."""
    n = 1
    candidate = f"{base_batch}-{suffix}{n}"
    while FGBatch.query.filter_by(batch_no=candidate).first() is not None:
        n += 1
        candidate = f"{base_batch}-{suffix}{n}"
    return candidate


def _branch_warehouse(item, wtype):
    # Pehle item ke FG warehouse ki branch ka warehouse lo; fallback me koi bhi active warehouse
    branch_id = item.fg_warehouse.branch_id if item.fg_warehouse else None
    if branch_id is not None:
        wh = Warehouse.query.filter_by(branch_id=branch_id, warehouse_type=wtype, is_active=True, is_deleted=False).order_by(Warehouse.id).first()
        if wh is not None:
            return wh
    return Warehouse.query.filter_by(warehouse_type=wtype, is_active=True, is_deleted=False).order_by(Warehouse.id).first()


def review_stock_summary():
    """Dashboard Overview ke 'Needs attention' aur KPI ke liye: kul open items, KG, aur unit-wise totals."""
    open_items = (ReviewStockItem.query
                  .filter(ReviewStockItem.status == "Open", ReviewStockItem.remaining_qty > 0.00005)
                  .order_by(ReviewStockItem.id.desc()).all())
    total_kg = round(sum(i.remaining_kg for i in open_items), 2)
    by_unit = {}
    for item in open_items:
        u = item.unit_code or "unit"
        by_unit[u] = round(by_unit.get(u, 0.0) + item.remaining_qty, 4)
    unit_text = " · ".join(f"{qty:g} {u}" for u, qty in by_unit.items() if qty > 0.00005) or "0"
    return {"items": open_items, "count": len(open_items), "total_kg": total_kg, "by_unit": by_unit, "unit_text": unit_text}


@review_stock_bp.route("/review_stock")
def review_stock_list():
    tab = request.args.get("tab", "open")
    if tab not in ("open", "history"):
        tab = "open"
    summary = review_stock_summary()
    open_items = summary["items"]
    actions = ReviewStockAction.query.order_by(ReviewStockAction.id.desc()).limit(200).all()

    racks_by_wh = {}
    for item in open_items:
        wh = item.fg_warehouse or _branch_warehouse(item, "FG")
        if wh and wh.id not in racks_by_wh:
            racks = Rack.query.filter_by(warehouse_id=wh.id, is_active=True, is_deleted=False).order_by(Rack.name).all()
            racks_by_wh[wh.id] = [{"id": r.id, "name": r.name} for r in racks]

    products = (Product.query.filter(Product.is_deleted == False, Product.is_active == True, Product.output_rm_id.is_(None))
                .order_by(Product.name).all())
    divert_products = [
        {
            "id": p.id,
            "name": p.name,
            "code": p.code,
            "unit": p.base_unit.code if p.base_unit else "",
            "allow_decimal": bool(p.base_unit.allow_decimal) if p.base_unit else True,
            "unit_weight": float(p.unit_weight or 1),
        }
        for p in products
    ]

    item_rows = []
    for item in open_items:
        wh = item.fg_warehouse or _branch_warehouse(item, "FG")
        wh_id = wh.id if wh else 0
        item_rows.append({
            "item": item,
            "wh_id": wh_id,
            "payload": {
                "id": item.id,
                "review_no": item.review_no,
                "prod_no": item.production_order.prod_no if item.production_order else "",
                "batch_no": item.production_output.batch_no if item.production_output else "",
                "product_id": item.product_id,
                "product": item.product.name if item.product else "",
                "unit": item.unit_code or "unit",
                "allow_decimal": bool(item.product.base_unit.allow_decimal) if item.product and item.product.base_unit else True,
                "is_kg": item.is_kg_unit,
                "unit_weight": float(1 if item.is_kg_unit else (item.unit_weight or 1)),
                "remaining_qty": float(item.remaining_qty),
                "remaining_kg": float(item.remaining_kg),
                "racks": racks_by_wh.get(wh_id, []),
            },
        })

    kpi = {
        "open_count": summary["count"],
        "total_kg": summary["total_kg"],
        "unit_text": summary["unit_text"],
        "actions_count": ReviewStockAction.query.count(),
        "cleared_kg": round(sum(a.kg for a in actions), 2),
    }
    return render_template(
        "review_stock.html",
        active_nav="review_stock",
        tab=tab,
        item_rows=item_rows,
        actions=actions,
        divert_products=divert_products,
        kpi=kpi,
    )


def _read_qty(item):
    qty = request.form.get("qty", type=float)
    if qty is None or qty <= 0:
        return None, "Enter a quantity greater than zero."
    if qty > item.remaining_qty + 0.00005:
        return None, f"Only {item.remaining_qty:g} {item.unit_code} is left in Review Stock."
    allow_dec = bool(item.product.base_unit.allow_decimal) if item.product and item.product.base_unit else True
    if not allow_dec and abs(qty - round(qty)) > 1e-4:
        return None, f"Quantity for {item.unit_code} must be a whole number (decimals are disabled in Unit master)."
    qty = float(int(round(min(qty, item.remaining_qty)))) if not allow_dec else q4(min(qty, item.remaining_qty))
    return qty, None


def _finish_item(item, qty):
    item.remaining_qty = q4(max(item.remaining_qty - qty, 0.0))
    if item.remaining_qty <= 0.00005:
        item.remaining_qty = 0.0
        item.status = "Cleared"


@review_stock_bp.route("/review_stock/<int:item_id>/approve", methods=["POST"])
def review_stock_approve(item_id):
    """Rasta 1: Dobara check karke OK -> seedha Finished Goods (FG) stock me."""
    item = ReviewStockItem.query.filter_by(id=item_id).first_or_404()
    if item.status != "Open" or item.remaining_qty <= 0.00005:
        flash("This review stock item is already cleared.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    qty, err = _read_qty(item)
    if err:
        flash(err, "error")
        return redirect(url_for("review_stock.review_stock_list"))
    fg_wh = item.fg_warehouse or _branch_warehouse(item, "FG")
    if fg_wh is None:
        flash("No active Finished goods (FG) warehouse found.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    rack_raw = (request.form.get("rack_id") or "").strip()
    rack_id = int(rack_raw) if rack_raw.isdigit() else None
    if rack_id is not None:
        valid_racks = {r.id for r in Rack.query.filter_by(warehouse_id=fg_wh.id, is_active=True, is_deleted=False).all()}
        if rack_id not in valid_racks:
            flash("Choose a rack belonging to the finished goods warehouse.", "error")
            return redirect(url_for("review_stock.review_stock_list"))
    note = (request.form.get("note") or "").strip()[:255]
    kg = round(qty * (1 if item.is_kg_unit else (item.unit_weight or 1)), 3)

    batch_no = _next_batch_no(item.production_output.batch_no, "OK")
    batch = FGBatch(
        batch_no=batch_no, kind="FG", product_id=item.product_id,
        production_order_id=item.production_order_id, output_id=item.production_output_id,
        mfg_date=today_ist(), unit_cost=item.production_output.unit_cost or 0, rack_id=rack_id,
    )
    db.session.add(batch)
    db.session.flush()
    db.session.add(FGMovement(
        batch_id=batch.id, warehouse_id=fg_wh.id, movement_date=today_ist(),
        # Value = output ki per-unit material cost x qty (pehle 0 tha, to FG valuation me ye maal zero ka dikhta tha)
        movement_type="REVIEW_OK", qty=qty, value=q2((item.production_output.unit_cost or 0) * qty),
        ref_type="REVIEW", ref_id=item.id, ref_no=item.review_no,
        note=note or f"Approved from Review Stock ({item.review_no})",
    ))
    _finish_item(item, qty)
    db.session.add(ReviewStockAction(
        item=item, action_type="APPROVE", qty=qty, kg=kg,
        target_product_id=item.product_id, target_qty=qty, target_batch_no=batch_no,
        note=note or None, acted_by_id=auth_service.actor_id(),
    ))
    db.session.commit()
    flash(f"Approved {qty:g} {item.unit_code} from {item.review_no} into Finished Goods as batch {batch_no}.", "success")
    return redirect(url_for("review_stock.review_stock_list"))


@review_stock_bp.route("/review_stock/<int:item_id>/divert", methods=["POST"])
def review_stock_divert(item_id):
    """Rasta 2: Chhote spool / dusre product me divert -> naye product ke FG stock me."""
    item = ReviewStockItem.query.filter_by(id=item_id).first_or_404()
    if item.status != "Open" or item.remaining_qty <= 0.00005:
        flash("This review stock item is already cleared.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    qty, err = _read_qty(item)
    if err:
        flash(err, "error")
        return redirect(url_for("review_stock.review_stock_list"))
    target_id = request.form.get("target_product_id", type=int)
    target_product = Product.query.filter_by(id=target_id, is_deleted=False, is_active=True).first() if target_id else None
    if target_product is None or target_product.output_rm_id is not None:
        flash("Select a valid target finished goods product.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    target_qty = request.form.get("target_qty", type=float)
    if target_qty is None or target_qty <= 0:
        flash("Enter the quantity made in the target spool/product (must be greater than zero).", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    t_unit = target_product.base_unit.code if target_product.base_unit else ""
    allow_target_decimal = bool(target_product.base_unit.allow_decimal) if target_product.base_unit else True
    is_target_kg = t_unit.upper() in ("KG", "KGS", "")
    if not allow_target_decimal:
        if abs(target_qty - round(target_qty)) > 1e-4:
            flash(f"Target quantity for {t_unit} must be a whole number (set in Masters → Units).", "error")
            return redirect(url_for("review_stock.review_stock_list"))
        target_qty = float(int(round(target_qty)))
    else:
        target_qty = q4(target_qty)
    fg_wh = item.fg_warehouse or _branch_warehouse(item, "FG")
    if fg_wh is None:
        flash("No active Finished goods (FG) warehouse found.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    rack_raw = (request.form.get("rack_id") or "").strip()
    rack_id = int(rack_raw) if rack_raw.isdigit() else None
    if rack_id is not None:
        valid_racks = {r.id for r in Rack.query.filter_by(warehouse_id=fg_wh.id, is_active=True, is_deleted=False).all()}
        if rack_id not in valid_racks:
            flash("Choose a rack belonging to the finished goods warehouse.", "error")
            return redirect(url_for("review_stock.review_stock_list"))
    note = (request.form.get("note") or "").strip()[:255]
    kg = round(qty * (1 if item.is_kg_unit else (item.unit_weight or 1)), 3)
    target_uw = 1.0 if is_target_kg else float(target_product.unit_weight or 1)
    target_kg = round(target_qty * target_uw, 3)
    leftover_kg = round(kg - target_kg, 3)
    if leftover_kg < -0.05:
        flash(f"{target_qty:g} {t_unit} requires {target_kg:g} KG, which exceeds {kg:g} KG taken from review.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    src_val = (item.production_output.unit_cost or 0) * qty
    target_unit_cost = round(src_val / target_qty, 4) if target_qty else 0

    batch_no = _next_batch_no(item.production_output.batch_no, "DIV")
    batch = FGBatch(
        batch_no=batch_no, kind="FG", product_id=target_product.id,
        production_order_id=item.production_order_id, output_id=item.production_output_id,
        mfg_date=today_ist(), unit_cost=target_unit_cost, rack_id=rack_id,
    )
    db.session.add(batch)
    db.session.flush()
    db.session.add(FGMovement(
        batch_id=batch.id, warehouse_id=fg_wh.id, movement_date=today_ist(),
        # Source qty ki poori material value naye spool batch par jaati hai (trim scrap ki value 0, baaki scrap jaisa)
        movement_type="REVIEW_DIVERT", qty=target_qty, value=q2(src_val),
        ref_type="REVIEW", ref_id=item.id, ref_no=item.review_no,
        note=note or f"Diverted {qty:g} {item.unit_code} from {item.review_no} to {target_product.name}",
    ))
    scrap_note = ""
    if leftover_kg > 0.0005:
        scrap_wh = _branch_warehouse(item, "SCRAP")
        if scrap_wh is not None:
            s_batch_no = _next_batch_no(item.production_output.batch_no, "DS")
            s_batch = FGBatch(
                batch_no=s_batch_no, kind="SCRAP", product_id=item.product_id,
                production_order_id=item.production_order_id, output_id=item.production_output_id,
                mfg_date=today_ist(), unit_cost=0,
            )
            db.session.add(s_batch)
            db.session.flush()
            db.session.add(FGMovement(
                batch_id=s_batch.id, warehouse_id=scrap_wh.id, movement_date=today_ist(),
                movement_type="REVIEW_DIVERT_SCRAP", qty=q4(leftover_kg), value=0,
                ref_type="REVIEW", ref_id=item.id, ref_no=item.review_no,
                note=f"Trim/leftover from diverting {item.review_no} to {int(target_qty)} {t_unit}",
            ))
            scrap_note = f" + {leftover_kg:g} KG leftover trim sent to Scrap yard ({s_batch_no})"
    _finish_item(item, qty)
    db.session.add(ReviewStockAction(
        item=item, action_type="DIVERT", qty=qty, kg=kg,
        target_product_id=target_product.id, target_qty=target_qty, target_batch_no=batch_no,
        note=(note + (f" ({leftover_kg:g} KG trim -> Scrap)" if leftover_kg > 0.0005 else ""))[:255] or None,
        acted_by_id=auth_service.actor_id(),
    ))
    db.session.commit()
    flash(f"Diverted {qty:g} {item.unit_code} into {target_qty:g} {t_unit} of {target_product.name} (batch {batch_no}){scrap_note}.", "success")
    return redirect(url_for("review_stock.review_stock_list"))


@review_stock_bp.route("/review_stock/<int:item_id>/recycle", methods=["POST"])
def review_stock_recycle(item_id):
    """Rasta 3: Melting me re-cycle ke liye bhejna -> Scrap / Re-melt yard me KG ke hisaab se."""
    item = ReviewStockItem.query.filter_by(id=item_id).first_or_404()
    if item.status != "Open" or item.remaining_qty <= 0.00005:
        flash("This review stock item is already cleared.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    qty, err = _read_qty(item)
    if err:
        flash(err, "error")
        return redirect(url_for("review_stock.review_stock_list"))
    scrap_wh = _branch_warehouse(item, "SCRAP")
    if scrap_wh is None:
        flash("No active Scrap warehouse found for re-melt stock.", "error")
        return redirect(url_for("review_stock.review_stock_list"))
    note = (request.form.get("note") or "").strip()[:255]
    kg = round(qty * (1 if item.is_kg_unit else (item.unit_weight or 1)), 3)

    batch_no = _next_batch_no(item.production_output.batch_no, "RM")
    batch = FGBatch(
        batch_no=batch_no, kind="SCRAP", product_id=item.product_id,
        production_order_id=item.production_order_id, output_id=item.production_output_id,
        mfg_date=today_ist(), unit_cost=0,
    )
    db.session.add(batch)
    db.session.flush()
    db.session.add(FGMovement(
        batch_id=batch.id, warehouse_id=scrap_wh.id, movement_date=today_ist(),
        movement_type="REVIEW_RECYCLE", qty=q4(kg), value=0,
        ref_type="REVIEW", ref_id=item.id, ref_no=item.review_no,
        note=note or f"Sent to Melting for re-cycle ({item.review_no})",
    ))
    _finish_item(item, qty)
    db.session.add(ReviewStockAction(
        item=item, action_type="RECYCLE", qty=qty, kg=kg,
        target_batch_no=batch_no, note=note or None, acted_by_id=auth_service.actor_id(),
    ))
    db.session.commit()
    flash(f"Sent {qty:g} {item.unit_code} ({kg:g} KG) from {item.review_no} to Melting re-cycle (scrap batch {batch_no}).", "success")
    return redirect(url_for("review_stock.review_stock_list"))
