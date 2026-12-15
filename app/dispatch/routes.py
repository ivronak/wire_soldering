# Sales S3 — Dispatch: Ordered quotation ka maal customer ko bhejna (Delivery Challan). Tabs: To dispatch / Dispatched / Cancelled.
# Stock ka hisaab app/dispatch/stock.py me. Quotation (Finalize ke baad) aur Finished goods (FG batches) se juda hai.
from datetime import date, datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.accounts.posting import VoucherError
from app.extensions import db
from app.inventory.money import q4
from app.models import DeliveryChallan, Quotation
from app.dispatch.box import box_stock, get_box, give_back_boxes, packing_materials, set_box, set_boxes, use_boxes
from app.dispatch.documents import DOC_KEYS, DOC_LABELS, MODES, doc_urls, plan_of, read_plan, tc_rows
from app.dispatch.stock import (DispatchError, availability, batch_view, cancel_challan, create_challan, dispatch_challan, dispatched_qty, dispatch_state,
                                invoice_ready, lent_out, pending_qty)
from app.inventory.posting import InventoryError
from app.models import RawMaterial
from app.production_orders.scheduler import today_ist

dispatch_bp = Blueprint("dispatch", __name__, template_folder="templates")

TABS = ("todo", "ready", "done", "cancelled")


def _batch_choices(line, view):
    # Drawer ke "Choose batches" ke liye: is product ke har batch me kitna maal, kiske order ka, aur is line ko kitna bina reason ke mil sakta hai
    rows = []
    for r in view:
        owner = r["owner"]
        mine = owner is not None and (owner.id == line.id or owner.quotation_id == line.quotation_id)
        order = r["batch"].production_order
        if mine:
            label = f"For {owner.quotation.quote_no}"
        elif owner is not None:
            label = f"Kept for {owner.quotation.quote_no}"
        else:
            label = "In-house / extra stock"
        rows.append({"batch_id": r["batch"].id, "batch_no": r["batch"].batch_no, "prod_no": order.prod_no if order else None, "balance": r["balance"],
                     "label": label, "mine": mine, "free_ok": q4((r["reserved"] if mine else 0) + r["free"]),
                     "borrow_max": r["reserved"] if (owner is not None and not mine) else 0.0, "kept_for": owner.quotation.quote_no if (owner is not None and not mine) else None})
    return rows


def _line_row(line, view):
    # Ek quotation line ka dispatch haal: ordered / gaya / baaki / abhi kitna de sakte hain
    avail = availability(line, view)
    order = line.production_order
    return {"line_id": line.id, "product": line.product.name, "code": line.product.code, "unit": line.product.base_unit.code if line.product.base_unit else "",
            "ordered": line.qty, "dispatched": dispatched_qty(line), "pending": pending_qty(line), "own": avail["own"], "free": avail["free"],
            "available": avail["available"], "prod_no": order.prod_no if order else None, "prod_status": order.status if order else None,
            "batches": _batch_choices(line, view)}


def todo_rows():
    # Ordered quotations jinme abhi kuch dispatch hona baaki hai
    rows = []
    quotations = Quotation.query.filter_by(status="Ordered", is_deleted=False).order_by(Quotation.needed_by_date.is_(None), Quotation.needed_by_date, Quotation.id).all()
    for quotation in quotations:
        views = {}
        lines = []
        for line in quotation.lines:
            if line.product_id not in views:
                views[line.product_id] = batch_view(line.product_id)
            lines.append(_line_row(line, views[line.product_id]))
        if not any(row["pending"] > 0.00005 for row in lines):
            continue
        ready = sum(min(row["pending"], row["available"]) for row in lines)
        rows.append({"q": quotation, "lines": lines, "lent": lent_out(quotation), "state": dispatch_state(quotation), "any_ready": any((row["available"] > 0.00005 or row["batches"]) and row["pending"] > 0.00005 for row in lines),
                     "late": quotation.needed_by_date is not None and quotation.needed_by_date < date.today(), "ready": ready})
    return rows


@dispatch_bp.route("/dispatch")
def dispatch_list():
    tab = (request.args.get("tab") or "todo").strip().lower()
    if tab not in TABS:
        tab = "todo"
    todo = todo_rows()
    by_status = {key: DeliveryChallan.query.filter_by(status=status, is_deleted=False).order_by(DeliveryChallan.id.desc()).all()
                 for key, status in (("ready", "Ready"), ("done", "Dispatched"), ("cancelled", "Cancelled"))}
    counts = {"todo": len(todo), "ready": len(by_status["ready"]), "done": len(by_status["done"]), "cancelled": len(by_status["cancelled"])}
    drawer = [{"id": r["q"].id, "no": r["q"].quote_no, "customer": r["q"].customer.name, "lines": r["lines"]} for r in todo]
    return render_template("dispatch.html", active_nav="dispatch", tab=tab, counts=counts, todo=todo, challans=by_status.get(tab, []), invoice_ready=invoice_ready,
                           drawer=drawer, today=today_ist().isoformat(), open_q=request.args.get("q", type=int),
                           box=get_box(), box_stock=box_stock(), box_materials=packing_materials())


@dispatch_bp.route("/dispatch/box", methods=["POST"])
def dispatch_box_save():
    # Standard box ki setting: kaunsa packing material + kitne KG ka (client: sab items ka ek hi 20 KG corrugated box)
    material = db.session.get(RawMaterial, request.form.get("raw_material_id", type=int) or 0)
    if material is None or material.is_deleted or not material.is_packing:
        flash("Choose a packing material for the standard box.", "error")
        return redirect(url_for("dispatch.dispatch_list"))
    kg = request.form.get("box_kg", type=float)
    if kg is None or kg <= 0 or kg > 1000:
        flash("Enter the box size in KG (more than 0).", "error")
        return redirect(url_for("dispatch.dispatch_list"))
    set_box(material, kg)
    db.session.commit()
    flash(f"Standard box saved: {material.name}, {kg:g} KG per box.", "success")
    return redirect(url_for("dispatch.dispatch_list"))


@dispatch_bp.route("/dispatch/add/<int:quotation_id>", methods=["POST"])
def dispatch_add(quotation_id):
    quotation = Quotation.query.filter_by(id=quotation_id, is_deleted=False).first_or_404()
    back = redirect(url_for("dispatch.dispatch_list", q=quotation.id))
    if quotation.status != "Ordered":
        flash("Only a finalized (Ordered) quotation can be dispatched.", "error")
        return redirect(url_for("dispatch.dispatch_list"))
    raw_date = (request.form.get("challan_date") or "").strip()
    try:
        challan_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError:
        flash("Enter a valid dispatch date.", "error")
        return back
    if challan_date > today_ist():
        flash("The dispatch date cannot be in the future.", "error")
        return back
    wanted = {}
    picks = {}
    for line in quotation.lines:
        if request.form.get(f"mode_{line.id}") == "pick":
            # User ne batch khud chune: har batch ka pick_<line>_<batch> qty
            chosen = []
            for row in batch_view(line.product_id):
                raw = (request.form.get(f"pick_{line.id}_{row['batch'].id}") or "").strip()
                if not raw:
                    continue
                try:
                    qty = float(raw)
                except ValueError:
                    flash(f"{line.product.name}: enter a valid quantity for batch {row['batch'].batch_no}.", "error")
                    return back
                if qty < 0:
                    flash(f"{line.product.name}: quantity cannot be negative.", "error")
                    return back
                if qty > 0.00005:
                    chosen.append((row["batch"].id, qty))
            if chosen:
                picks[line] = chosen
            continue
        raw = (request.form.get(f"qty_{line.id}") or "").strip()
        if not raw:
            continue
        try:
            qty = float(raw)
        except ValueError:
            flash(f"{line.product.name}: enter a valid quantity.", "error")
            return back
        if qty < 0:
            flash(f"{line.product.name}: quantity cannot be negative.", "error")
            return back
        if qty <= 0.00005:
            continue
        avail = availability(line)
        if qty > avail["available"] + 0.00005:
            flash(f"{line.product.name}: only {avail['available']:g} is in stock ({avail['own']:g} for this order + {avail['free']:g} extra stock), but {qty:g} was entered. "
                  "To use another quotation's goods, choose the batches.", "error")
            return back
        wanted[line] = qty
    if not wanted and not picks:
        flash("Enter a quantity for at least one product.", "error")
        return back
    # Packing ab Dispatch par: plant me kitne standard box use hue, wo haath se likhte hain (khaali = 0)
    boxes_raw = (request.form.get("boxes_used") or "").strip()
    try:
        boxes = int(boxes_raw) if boxes_raw else 0
    except ValueError:
        boxes = -1
    if boxes < 0 or boxes > 100000:
        flash("Boxes used must be a whole number (0 or more).", "error")
        return back
    try:
        challan = create_challan(quotation, challan_date, wanted, transporter=(request.form.get("transporter") or "").strip()[:100] or None,
                                 vehicle_no=(request.form.get("vehicle_no") or "").strip().upper()[:20] or None,
                                 notes=(request.form.get("notes") or "").strip()[:255] or None,
                                 picks=picks, borrow_reason=(request.form.get("borrow_reason") or "").strip())
        set_boxes(challan, boxes)
    except (DispatchError, InventoryError) as error:
        db.session.rollback()
        flash(str(error), "error")
        return back
    db.session.commit()
    flash(f"Challan {challan.challan_no} is ready for {quotation.quote_no}. Make the invoice, then press Dispatch. The goods stay in stock until then.", "success")
    return redirect(url_for("dispatch.dispatch_documents", challan_id=challan.id))


@dispatch_bp.route("/dispatch/<int:challan_id>/go", methods=["POST"])
def dispatch_go(challan_id):
    # "Dispatch" button: sirf invoice (Posted) ke baad. Yahi stock ghatata hai (maal + box) aur challan ko Dispatched karta hai.
    challan = DeliveryChallan.query.filter_by(id=challan_id, is_deleted=False).first_or_404()
    back = redirect(url_for("dispatch.dispatch_documents", challan_id=challan.id))
    try:
        dispatch_challan(challan, today_ist())
        use_boxes(challan)
    except (DispatchError, InventoryError, VoucherError) as error:
        db.session.rollback()
        flash(str(error), "error")
        return back
    db.session.commit()
    flash(f"Challan {challan.challan_no} is dispatched with invoice {challan.invoice.invoice_no}. The goods are out of stock.", "success")
    return redirect(url_for("dispatch.dispatch_list", tab="done"))


@dispatch_bp.route("/dispatch/<int:challan_id>/cancel", methods=["POST"])
def dispatch_cancel(challan_id):
    challan = DeliveryChallan.query.filter_by(id=challan_id, is_deleted=False).first_or_404()
    was_ready = challan.status == "Ready"
    back = redirect(url_for("dispatch.dispatch_list", tab="ready" if was_ready else "done"))
    if challan.status not in ("Ready", "Dispatched"):
        flash("This challan is already cancelled.", "error")
        return back
    if challan.invoice_id is not None:
        flash(f"This challan is billed in invoice {challan.invoice.invoice_no}. Cancel the invoice first.", "error")
        return back
    reason = (request.form.get("reason") or "").strip()[:255]
    if len(reason) < 3:
        flash("Write why the challan is cancelled.", "error")
        return back
    cancel_challan(challan, reason)
    give_back_boxes(challan)                  # box ka stock bhi wapas (boxes_used purane record ke liye waisa hi rehta hai)
    challan.cancelled_at = datetime.utcnow()
    db.session.commit()
    flash(f"Challan {challan.challan_no} cancelled. " + ("The goods are free again." if was_ready else "The goods are back in finished goods stock."), "success")
    return redirect(url_for("dispatch.dispatch_list", tab="cancelled"))


@dispatch_bp.route("/dispatch/<int:challan_id>/print")
def dispatch_print(challan_id):
    challan = DeliveryChallan.query.filter_by(id=challan_id, is_deleted=False).first_or_404()
    return render_template("challan_print.html", c=challan, q=challan.quotation)


def _live_challan(challan_id):
    return DeliveryChallan.query.filter_by(id=challan_id, is_deleted=False).first_or_404()


@dispatch_bp.route("/dispatch/<int:challan_id>/documents")
def dispatch_documents(challan_id):
    # Point 10: All-in-One — is challan ke saare documents ek screen par (Challan, Invoice, Packing List, Bilty, TC) + kaunsa kaise jayega
    challan = _live_challan(challan_id)
    tcs = tc_rows(challan)
    return render_template("dispatch_documents.html", active_nav="dispatch", c=challan, q=challan.quotation, plan=plan_of(challan), modes=MODES,
                           labels=DOC_LABELS, keys=DOC_KEYS, urls=doc_urls(challan, tcs), tcs=tcs, boxes=challan.boxes_used,
                           invoice_ok=invoice_ready(challan))


@dispatch_bp.route("/dispatch/<int:challan_id>/documents/save", methods=["POST"])
def dispatch_documents_save(challan_id):
    # Bilty / e-Way / e-Invoice ke number (haath se) + documents ka plan
    challan = _live_challan(challan_id)
    back = redirect(url_for("dispatch.dispatch_documents", challan_id=challan.id))
    if challan.status == "Cancelled":
        flash("A cancelled challan cannot be changed.", "error")
        return back
    if challan.status == "Ready":
        # Plant me kitne box lage, wo dispatch se pehle tak badal sakte hain (stock Dispatch dabane par ghatta hai)
        boxes_raw = (request.form.get("boxes_used") or "").strip()
        try:
            boxes = int(boxes_raw) if boxes_raw else 0
            if boxes < 0 or boxes > 100000:
                raise ValueError
            set_boxes(challan, boxes)
        except ValueError:
            flash("Boxes used must be a whole number (0 or more).", "error")
            return back
        except InventoryError as error:
            db.session.rollback()
            flash(str(error), "error")
            return back
    challan.lr_no = (request.form.get("lr_no") or "").strip()[:40] or None
    challan.eway_no = (request.form.get("eway_no") or "").strip()[:20] or None
    challan.transporter = (request.form.get("transporter") or "").strip()[:100] or None
    challan.vehicle_no = (request.form.get("vehicle_no") or "").strip().upper()[:20] or None
    challan.doc_plan = read_plan(request.form)
    bill = challan.invoice
    # 6.5: Ack / QR bhar chuke hon to IRN "e-Invoice details" screen se hi badalta hai, warna IRN aur QR alag ho jayenge
    if bill is not None and bill.status != "Cancelled" and not (bill.ack_no or bill.ack_date or bill.signed_qr):
        bill.irn = (request.form.get("irn") or "").strip()[:64] or None
    db.session.commit()
    flash("Documents saved.", "success")
    return back


@dispatch_bp.route("/dispatch/<int:challan_id>/bilty")
def dispatch_bilty(challan_id):
    # Transport Bilty (LR) ka print: kaun bhej raha, kisko, kya kitna, kitne box, gaadi / LR / e-Way number. Rate nahi chhapta.
    challan = _live_challan(challan_id)
    return render_template("bilty_print.html", c=challan, q=challan.quotation, box=get_box())


@dispatch_bp.route("/dispatch/<int:challan_id>/bundle")
def dispatch_bundle(challan_id):
    # Jin documents par "Print" tick hai wo ek page par (iframe me), ek saath print karne ke liye
    challan = _live_challan(challan_id)
    plan = plan_of(challan)
    urls = doc_urls(challan)
    items = []
    for key in DOC_KEYS:
        if "print" not in plan[key]:
            continue
        if key == "tc":
            items += [{"label": f"TC {i + 1}", "url": u} for i, u in enumerate(urls["tc"])]
        elif urls.get(key):
            items.append({"label": DOC_LABELS[key], "url": urls[key]})
    return render_template("dispatch_bundle.html", c=challan, items=items)


@dispatch_bp.route("/dispatch/<int:challan_id>/packing_list")
def dispatch_packing_list(challan_id):
    # Point 4: Packing List — kya kitna kis batch se gaya + kitne standard box (plant ne gine). Rate nahi chhapta.
    challan = DeliveryChallan.query.filter_by(id=challan_id, is_deleted=False).first_or_404()
    return render_template("packing_list_print.html", c=challan, q=challan.quotation, box=get_box())
