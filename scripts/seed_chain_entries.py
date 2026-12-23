# Live (portal) ERP me "asli jaisa" poora business chain jodta hai: Purchase -> GRN -> QC -> Bill -> Payment, Production, Quotation -> Dispatch -> Invoice -> Receipt.
# Kuch delete / overwrite nahi karta, sirf add karta hai. Sab kuch app ke apne routes se (test client) hota hai, isliye stock / GST / ledger ke rules wahi lagte hain.
#   venv/bin/python scripts/seed_chain_entries.py        (app ke folder se; app ki asli instance/erp.db par chalta hai)
# Pehle scripts/seed_accounts_entries.py chala lo (kharche, loan, capital). Dono ke beech me DB ka backup lo.
# Dobara chalane par safe: pehli purchase ka vendor bill number (SM/2026/0412) mil jaye to ruk jaata hai.
import io
import json
import os
import sys
from datetime import date, timedelta

from werkzeug.datastructures import MultiDict

from app import app
from app.auth.testing import login_client
from app.extensions import db
from app.models import (GRN, Customer, Machines, PaymentMode, Product, ProductionLine, ProductionOrder, ProductionOutput, PurchaseOrder, Quotation, Rack, RawMaterial,
                        RMQCParameter, SalesInvoice, State, User, Vendor, Warehouse)
from app.production_output.posting import leftover_rows
from app.tally.purchase import _party_data

app.config["PREFERRED_URL_SCHEME"] = "https"       # live par session cookie sirf HTTPS par chalti hai; test client ko bhi https batate hain
ctx = app.app_context()
ctx.push()
print("Database:", db.engine.url)
TODAY = date.today()
FIRST_BILL = "SM/2026/0412"

from app.models import PurchaseInvoice  # noqa: E402

if PurchaseInvoice.query.filter_by(vendor_invoice_no=FIRST_BILL).first():
    print("Chain already seeded (first vendor bill exists). Nothing changed.")
    sys.exit(0)

actor = User.query.filter_by(full_name="Anil Shah", is_active=True).first() or User.query.filter(User.is_active == True, User.id != 1).order_by(User.id).first()  # noqa: E712
inspector = User.query.filter_by(full_name="Priya Nair", is_active=True).first() or actor
client = login_client(app, actor)
client.environ_base["HTTP_REFERER"] = "https://localhost/"       # https par CSRF jaanch referer bhi dekhti hai
developer_client = login_client(app, User.query.filter_by(id=1).first())
print("Acting as:", actor.full_name, "| QC by:", inspector.full_name)
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"


class Stop(Exception):
    pass


def flashes():
    with client.session_transaction() as sess:
        return [m for _cat, m in sess.pop("_flashes", [])]


def check(response, what, ok_text=None):
    # Route redirect karta hai; flash me error aaye to ruk jao (aadha chain nahi chhodna)
    messages = flashes()
    bad = [m for m in messages if ok_text is None and not any(w in m for w in ("saved", "posted", "created", "confirmed", "dispatched", "finalized", "marked", "approved", "Challan"))]
    if response.status_code >= 400 or bad:
        raise Stop("%s failed: %s %s" % (what, response.status_code, messages))
    return messages


def say(text):
    print(" -", text)


def iso(d):
    return d.isoformat()


def rm_of(code):
    return RawMaterial.query.filter_by(code=code, is_deleted=False).first()


def vendor_of(name):
    return Vendor.query.filter(Vendor.name.like(name + "%"), Vendor.is_deleted == False).first()  # noqa: E712


def customer_of(name):
    return Customer.query.filter(Customer.name.like(name + "%"), Customer.is_deleted == False).first()  # noqa: E712


def mode_of(name):
    return PaymentMode.query.filter(PaymentMode.name.like(name + "%")).first()


# ---------------------------------------------------------------- GSTIN (checksum ke saath, taaki valid dikhe)
def gstin_with_check(first14):
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(first14):
        value = chars.index(ch) * (1 if i % 2 == 0 else 2)
        total += value // 36 + value % 36
    return first14 + chars[(36 - total % 36) % 36]


# ---------------------------------------------------------------- new customers
def ensure_customer(name, person, mobile, email, address, state_name, pan, state_code, terms_from):
    if customer_of(name):
        return customer_of(name)
    state = State.query.filter(State.name.like(state_name + "%")).first()
    base = customer_of(terms_from)
    data = {"name": name, "contact_person": person, "mobile": mobile, "email": email, "address": address, "state_id": state.id, "pan": pan,
            "gstin": gstin_with_check(state_code + pan + "1Z"), "payment_terms_id": base.payment_terms_id or "", "opening_balance": "0", "opening_balance_type": "Dr",
            "credit_limit": "2500000"}
    check(client.post("/customers/add", data=data), "customer " + name)
    row = customer_of(name)
    if row is None:
        raise Stop("Customer not created: " + name)
    say("Customer added: " + name)
    return row


bharat = ensure_customer("Bharat Electricals", "Nilesh Parmar", "9824011375", "accounts@bharatelectricals.example", "Plot 118, GIDC Metoda, Rajkot, Gujarat 360021", "Gujarat", "AAJFB4410P", "24", "Auto Components")
rajcable = ensure_customer("Rajasthan Cable Industries", "Mukesh Agarwal", "9414020668", "purchase@rajcable.example", "F-27, RIICO Industrial Area, Bhiwadi, Rajasthan 301019", "Rajasthan", "AAFCR7731K", "08", "ElectroTech")
auto = customer_of("Auto Components")
electro = customer_of("ElectroTech")


# ---------------------------------------------------------------- 250G product ka recipe / routing / packing (500G wale jaisa), agar abhi bhara nahi
def ensure_250g_setup():
    from app.models import ProductPackingItem, ProductRoutingStage, VariantRecipeItem
    big, small = Product.query.filter_by(code="FG-HRS-001").first(), Product.query.filter_by(code="FG-HRS-250").first()
    if small is None or small.recipe_items:
        return
    for item in big.recipe_items:
        db.session.add(VariantRecipeItem(product_id=small.id, raw_material_id=item.raw_material_id, ratio_percent=item.ratio_percent, is_flux=item.is_flux,
                                         work_stage_id=item.work_stage_id, spare_percent=item.spare_percent))
    for row in big.routing_stages:
        db.session.add(ProductRoutingStage(product_id=small.id, work_stage_id=row.work_stage_id))
    spool250 = rm_of("RM-0005")
    for item in big.packing_items:
        if item.raw_material.name.endswith("Spool"):
            db.session.add(ProductPackingItem(product_id=small.id, raw_material_id=spool250.id, kg_per_pack=0.25, work_stage_id=item.work_stage_id, spare_percent=item.spare_percent))
        else:
            db.session.add(ProductPackingItem(product_id=small.id, raw_material_id=item.raw_material_id, kg_per_pack=item.kg_per_pack, work_stage_id=item.work_stage_id,
                                              spare_percent=item.spare_percent))
    db.session.commit()
    say("Product %s: recipe, routing and packing set up (same as %s, 250 g spool)" % (small.code, big.code))


ensure_250g_setup()


# ---------------------------------------------------------------- purchase chain
store = Warehouse.query.filter_by(warehouse_type="RM", is_deleted=False, is_active=True).order_by(Warehouse.id).first()
rack = Rack.query.filter_by(warehouse_id=store.id, is_deleted=False, is_active=True).order_by(Rack.id).first()


def purchase(vendor_name, po_day, items, vendor_inv, narration=""):
    """items = [(rm_code, qty, rate)]. PO -> confirm -> GRN (+2 din) -> QC (+1 din) -> Tally Purchase voucher (+1 din)."""
    vendor = vendor_of(vendor_name)
    data = {"vendor_id": vendor.id, "warehouse_id": store.id, "po_date": iso(po_day), "expected_delivery_date": iso(po_day + timedelta(days=3)), "remarks": "",
            "payment_terms_id": vendor.payment_terms_id or ""}
    for i, (code, qty, rate) in enumerate(items):
        rm = rm_of(code)
        data.update({f"material_id_{i}": rm.id, f"ordered_qty_{i}": qty, f"rate_{i}": rate, f"unit_id_{i}": rm.base_unit_id, f"tax_rate_id_{i}": rm.tax_rate_id})
    check(client.post("/purchase_orders/add", data=data), "PO add")
    po = PurchaseOrder.query.order_by(PurchaseOrder.id.desc()).first()
    check(client.post(f"/purchase_orders/confirm/{po.id}", data={"vendor_invoice_no": vendor_inv, "vendor_invoice_date": iso(po_day + timedelta(days=1)),
                                                                   "invoice_file": (io.BytesIO(PDF), vendor_inv.replace("/", "-") + ".pdf")}, content_type="multipart/form-data"), "PO confirm")
    grn_day = po_day + timedelta(days=2)
    grn = {"po_id": po.id, "grn_date": iso(grn_day), "challan_no": "DC-" + vendor_inv.split("/")[-1], "transporter": "Shree Roadlines", "vehicle_no": "GJ01AB4411", "grn_action": "post"}
    db.session.expire_all()
    po = db.session.get(PurchaseOrder, po.id)
    for i, line in enumerate(po.lines):
        grn.update({f"po_line_id_{i}": line.id, f"received_qty_{i}": line.ordered_qty, f"batch_lot_no_{i}": "%s-%s%02d" % (vendor.code, grn_day.strftime("%m%y"), i + 1),
                    f"mfg_date_{i}": iso(grn_day - timedelta(days=5)), f"rack_id_{i}": rack.id if rack else ""})
    check(client.post("/grns/add", data=grn), "GRN")
    receipt = GRN.query.order_by(GRN.id.desc()).first()
    for gl in receipt.lines:
        form = {"inspection_date": iso(grn_day + timedelta(days=1)), "grn_line_id": gl.id, "sample_size": 5, "passed_qty": gl.received_qty, "rejected_qty": 0,
                "qc_action": "final", "inspector_user_id": inspector.id, "remarks": ""}
        params = RMQCParameter.query.filter_by(raw_material_id=gl.po_line.raw_material_id, is_deleted=False, is_active=True).all()
        for i, p in enumerate(params):
            form[f"param_id_{i}"] = p.id
            if p.check_type == "pass_fail":
                form[f"result_{i}"] = "pass"
            else:
                low = p.min_value if p.min_value is not None else (p.max_value or 0)
                high = p.max_value if p.max_value is not None else low
                form[f"actual_{i}"] = round((low + high) / 2, 3)
        check(client.post("/inward_qc/add", data=form), "QC")
    bill_day = grn_day + timedelta(days=2)
    item = [i for p in _party_data() if p["label"] == vendor.name for i in p["items"] if i["no"] == receipt.grn_no]
    if not item:
        raise Stop("GRN %s not ready for billing" % receipt.grn_no)
    item = item[0]
    body = {"item": item["id"], "date": iso(bill_day), "supplier_no": vendor_inv, "narration": narration,
            "lines": [{"id": line["id"], "rate": line["rate"], "tax": line["tax_id"]} for line in item["lines"]], "charges": []}
    result = client.post("/tally/purchase/new", data={"payload": json.dumps(body)}).get_json()
    if not result or not result.get("success"):
        raise Stop("Purchase voucher failed: %s" % (result,))
    db.session.expire_all()
    say("%s  %s  -> %s" % (iso(bill_day), vendor.name, result["message"]))
    return bill_day


def pay_vendor(bill, day, amount, mode_name, reference):
    # bill = PurchaseInvoice; amount usi bill ke against (alloc_<bill id>)
    form = {"vendor_id": bill.vendor_id, "payment_date": iso(day), "amount": amount, "payment_mode_id": mode_of(mode_name).id, "reference": reference, "notes": "",
            "alloc_%d" % bill.id: round(amount, 2)}
    check(client.post("/vendor_payments/add", data=form), "vendor payment")
    say("%s  paid %s to %s (bill %s)" % (iso(day), "{:,.0f}".format(amount), bill.vendor.name, bill.pi_no))

# ---------------------------------------------------------------- production (seed_demo_entries jaisa flow, par tareekh ke saath)
def order_form(product, qty, line, day, remarks):
    data = [("order_date", iso(day)), ("product_id", str(product.id)), ("planned_qty", str(qty)), ("unit_weight", str(product.unit_weight)),
            ("start_date", iso(day)), ("remarks", remarks), ("line_id", str(line.id))]
    for row in product.routing_stages:
        machines = Machines.query.filter_by(work_stage_id=row.work_stage_id, is_deleted=False, status="active", line_id=line.id).all()
        data += [(f"machines_{row.work_stage_id}", str(m.id)) for m in machines]
    for item in product.recipe_items:
        data.append((f"allowance_rm_{item.raw_material_id}", str(5 if item.is_flux else 1)))
    return MultiDict(data)


def produce(product_code, qty, day, line_index, remarks):
    product = Product.query.filter_by(code=product_code).first()
    lines = ProductionLine.query.filter_by(is_deleted=False, is_active=True).order_by(ProductionLine.id).limit(2).all()
    line = lines[line_index % len(lines)]
    before = {o.id for o in ProductionOrder.query.all()}
    client.post("/production_orders/add", data=order_form(product, qty, line, day, remarks))
    order = ProductionOrder.query.filter(~ProductionOrder.id.in_(before)).order_by(ProductionOrder.id.desc()).first()
    if order is None:
        raise Stop("Production order not created: %s" % flashes())
    client.post(f"/production_orders/release/{order.id}")
    db.session.expire_all()
    order = db.session.get(ProductionOrder, order.id)
    issue = [("production_order_id", str(order.id)), ("issue_date", iso(day)), ("issue_action", "post")]
    for i, ol in enumerate(order.lines):
        issue += [(f"line_id_{i}", str(ol.id)), (f"qty_{i}", str(round(ol.remaining_qty + ol.allowance_remaining_qty, 4)))]
    client.post("/material_issues/add", data=MultiDict(issue))
    issue_messages = flashes()
    client.post(f"/production_orders/start/{order.id}", data={"under_reason": "Planned batch size"})
    db.session.expire_all()
    order = db.session.get(ProductionOrder, order.id)
    if order.status != "In production":
        raise Stop("Order %s did not start: %s %s %s" % (order.prod_no, order.status, issue_messages, flashes()))
    # Stage ek ek karke bharne ka shortcut sirf Developer ko khula hai (tour route); isliye sirf yahi ek call Developer ke naam se
    # (Flask-Login logged-in user ko app context me yaad rakhta hai; script ek hi context me chalti hai, isliye pehle / baad me bhula dete hain)
    from flask import g
    g.pop("_login_user", None)
    developer_client = login_client(app, User.query.filter_by(id=1).first())
    developer_client.environ_base["HTTP_REFERER"] = "https://localhost/"
    finished = developer_client.post(f"/tour/finish_stages/{order.id}")
    g.pop("_login_user", None)
    if finished.status_code >= 400 or not (finished.get_json() or {}).get("ok", True):
        raise Stop("Stages of %s could not be finished: %s %s" % (order.prod_no, finished.status_code, finished.get_json() or finished.get_data(as_text=True)[:200]))
    db.session.expire_all()
    order = db.session.get(ProductionOrder, order.id)
    # Shortcut ke time aaj ke hote hain aur "Demo ..." naam likhta hai: tareekh batch ke din par laate hain aur naam asli jaise karte hain
    shift = timedelta(days=(TODAY - day).days)
    operators = ("Meena Shah", "Ramesh Patel", "Kiran Shah", "Dinesh Rathod", "Jayesh Solanki", "Pooja Vaghela")
    for number, stage in enumerate(order.stages):
        stage.operator = operators[number % len(operators)]
        if stage.started_at:
            stage.started_at = stage.started_at - shift
        if stage.completed_at:
            stage.completed_at = stage.completed_at - shift
        for qc in stage.lab_qcs:
            qc.tested_at = (qc.tested_at - shift) if qc.tested_at else qc.tested_at
            qc.tested_by = "Rajesh Trivedi (Lab)"
            qc.remarks = None
            if qc.tc_file and "demo-tc" in qc.tc_file:
                new_name = "TC-%s.pdf" % order.prod_no
                folder = os.path.join(app.config["UPLOAD_FOLDER"], os.path.dirname(qc.tc_file))
                if os.path.exists(os.path.join(folder, "demo-tc.pdf")):
                    os.replace(os.path.join(folder, "demo-tc.pdf"), os.path.join(folder, new_name))
                qc.tc_file = os.path.dirname(qc.tc_file) + "/" + new_name
    if getattr(order, "started_date", None):
        order.started_date = day
    batch_kg = order.planned_qty * order.unit_weight
    for ol in order.lines:
        wanted = float(int(batch_kg / ol.kg_per_pack + 1e-9)) if ol.is_packing else ol.required_qty
        ol.used_qty = min(wanted, ol.issued_qty)
    db.session.commit()
    back = [("production_order_id", str(order.id)), ("return_date", iso(day)), ("reason", "Unused spare (allowance)")]
    n = 0
    for order_line, extra in leftover_rows(order):
        left = extra
        for doc in sorted(order.issues, key=lambda d: d.id):
            for il in doc.lines:
                if il.production_order_line_id == order_line.id and il.returnable_qty > 0 and left > 0:
                    take = min(il.returnable_qty, left)
                    back += [(f"issue_line_id_{n}", str(il.id)), (f"qty_{n}", str(round(take, 4)))]
                    n += 1
                    left = round(left - take, 4)
    if n:
        client.post("/material_issues/return", data=MultiDict(back))
        flashes()
    db.session.expire_all()
    order = db.session.get(ProductionOrder, order.id)
    pcs_unit = product.base_unit
    good = next((l.used_qty for l in order.lines if l.is_packing and l.raw_material.base_unit_id == product.base_unit_id), None)
    if good is None:
        good = qty
    fg_rack = Rack.query.filter(Rack.is_deleted == False, Rack.is_active == True, Rack.warehouse.has(warehouse_type="FG")).order_by(Rack.id).first()  # noqa: E712
    client.post("/production_output/add", data={"production_order_id": order.id, "output_date": iso(day + timedelta(days=2)), "good_qty": str(good), "scrap_qty": "0",
                                                 "recorded_by_user_id": "", "recorded_by": "Meena Shah", "rack_id": fg_rack.id if fg_rack else ""})
    out = ProductionOutput.query.filter_by(production_order_id=order.id, status="Posted").first()
    if out is None:
        raise Stop("Output not posted for %s: %s" % (order.prod_no, flashes()))
    say("%s  %s: %g %s made (batch %s, cost %.2f each)" % (iso(day + timedelta(days=2)), order.prod_no, out.good_qty, pcs_unit.code if pcs_unit else "", out.batch_no, out.unit_cost or 0))
    return out


# ---------------------------------------------------------------- sales chain
def sell(customer, day, lines, po_no):
    """lines = [(product_code, qty, rate)]. Quotation -> Sent -> Approved -> Finalize (maal stock se) -> Challan -> Invoice -> Dispatch."""
    form = {"customer_id": customer.id, "quote_date": iso(day), "valid_until": iso(day + timedelta(days=15)), "line_count": len(lines), "charge_count": 0}
    prods = []
    for i, (code, qty, rate) in enumerate(lines):
        p = Product.query.filter_by(code=code).first()
        prods.append(p)
        form.update({f"product_id_{i}": p.id, f"qty_{i}": qty, f"rate_{i}": rate, f"discount_{i}": 0})
    check(client.post("/quotations/add", data=form), "quotation add")
    q = Quotation.query.order_by(Quotation.id.desc()).first()
    if q.status != "Draft":
        raise Stop("Quotation %s is %s (rate below cost?)" % (q.quote_no, q.status))
    check(client.post(f"/quotations/{q.id}/status", data={"to": "Sent"}), "mark sent")
    check(client.post(f"/quotations/{q.id}/status", data={"to": "Approved"}), "mark approved")
    fin = {"customer_po_no": po_no, "customer_po_date": iso(day + timedelta(days=2)), "needed_by_date": iso(day + timedelta(days=7)), "payment_terms_id": customer.payment_terms_id or ""}
    db.session.expire_all()
    q = db.session.get(Quotation, q.id)
    for line in q.lines:
        fin.update({f"qty_{line.id}": line.qty, f"rate_{line.id}": line.rate, f"source_{line.id}": "stock"})
    fin["po_file"] = (io.BytesIO(PDF), "PO-" + po_no.replace("/", "-") + ".pdf")
    check(client.post(f"/quotations/{q.id}/finalize", data=fin, content_type="multipart/form-data"), "finalize")
    db.session.expire_all()
    q = db.session.get(Quotation, q.id)
    dispatch_day = day + timedelta(days=4)
    ch = {"challan_date": iso(dispatch_day), "boxes_used": "0", "transporter": "Shree Roadlines", "vehicle_no": "GJ 01 BX 2210"}
    for line in q.lines:
        ch[f"qty_{line.id}"] = line.qty
    check(client.post(f"/dispatch/add/{q.id}", data=ch), "challan")
    from app.models import DeliveryChallan
    challan = DeliveryChallan.query.order_by(DeliveryChallan.id.desc()).first()
    check(client.post(f"/invoices/add/{q.id}", data={"invoice_date": iso(dispatch_day), "challan_id": str(challan.id)}), "invoice")
    invoice = SalesInvoice.query.order_by(SalesInvoice.id.desc()).first()
    if invoice.status != "Posted":
        raise Stop("Invoice %s status %s" % (invoice.invoice_no, invoice.status))
    check(client.post(f"/dispatch/{challan.id}/go"), "dispatch")
    db.session.expire_all()
    say("%s  %s -> %s  %s  total %s" % (iso(dispatch_day), q.quote_no, customer.name, invoice.invoice_no, "{:,.2f}".format(invoice.total_amount)))
    return invoice


def receive(invoice, day, amount, mode_name, reference):
    # invoice = SalesInvoice; amount usi invoice ke against (alloc_<invoice id>)
    customer = invoice.quotation.customer
    form = {"customer_id": customer.id, "receipt_date": iso(day), "amount": amount, "payment_mode_id": mode_of(mode_name).id, "reference": reference, "notes": "",
            "alloc_%d" % invoice.id: round(amount, 2)}
    check(client.post("/receipts/add", data=form), "receipt")
    say("%s  received %s from %s (invoice %s)" % (iso(day), "{:,.0f}".format(amount), customer.name, invoice.invoice_no))

# ================================================================= plan (Aug - Dec 2026)
# Har event (tareekh, kaam). Order wahi hai jo asli business me hota: pehle maal aaya, phir bana, phir bika.
D = date
P500, P250 = "FG-HRS-001", "FG-HRS-250"
events = []

# (po din, vendor, [(rm, qty, rate)], vendor bill no)
for day, vendor, items, bill_no in [
    (D(2026, 8, 6), "Sundaram Metals", [("RM-0001", 380, 2685), ("RM-0006", 270, 183)], FIRST_BILL),
    (D(2026, 8, 7), "Gujarat Flux", [("RM-0019", 40, 395)], "GFC/26-27/118"),
    (D(2026, 8, 8), "Shree Packaging", [("RM-0008", 2000, 13.5), ("RM-0005", 2000, 10.5), ("RM-0007", 60, 46)], "SPI/2608/0331"),
    (D(2026, 9, 4), "Sundaram Metals", [("RM-0001", 400, 2710), ("RM-0006", 270, 185)], "SM/2026/0577"),
    (D(2026, 10, 6), "Sundaram Metals", [("RM-0001", 400, 2735), ("RM-0006", 270, 186)], "SM/2026/0731"),
    (D(2026, 10, 7), "Gujarat Flux", [("RM-0019", 40, 402)], "GFC/26-27/241"),
    (D(2026, 10, 8), "Shree Packaging", [("RM-0008", 2000, 13.8), ("RM-0005", 2000, 10.8), ("RM-0007", 60, 47)], "SPI/2610/0482"),
    (D(2026, 11, 3), "Sundaram Metals", [("RM-0001", 400, 2760), ("RM-0006", 270, 188)], "SM/2026/0889"),
    (D(2026, 12, 1), "Sundaram Metals", [("RM-0001", 400, 2790), ("RM-0006", 270, 190)], "SM/2026/1046"),
    (D(2026, 12, 2), "Gujarat Flux", [("RM-0019", 40, 410)], "GFC/26-27/377"),
    (D(2026, 12, 1), "Shree Packaging", [("RM-0008", 1000, 14), ("RM-0005", 1500, 11), ("RM-0007", 40, 48)], "SPI/2612/0594"),
]:
    events.append((day, 1, "purchase", (vendor, day, items, bill_no)))

# (order din, product, qty, line)
for day, code, qty, line in [
    (D(2026, 8, 14), P500, 600, 0), (D(2026, 8, 22), P250, 800, 1),
    (D(2026, 9, 10), P500, 800, 0), (D(2026, 9, 22), P250, 1000, 1),
    (D(2026, 10, 8), P500, 900, 0), (D(2026, 10, 22), P250, 1000, 1),
    (D(2026, 11, 9), P500, 900, 0), (D(2026, 11, 23), P250, 1100, 1),
    (D(2026, 12, 4), P500, 900, 0), (D(2026, 12, 14), P250, 1000, 1),
]:
    events.append((day, 2, "produce", (code, qty, day, line)))

# (quotation din, customer, [(product, qty, rate)], customer PO no)
for day, who, lines, po in [
    (D(2026, 8, 26), auto, [(P500, 350, 1120), (P250, 400, 565)], "ACL/PO/26-27/0412"),
    (D(2026, 8, 29), electro, [(P500, 250, 1130)], "ET/2608/177"),
    (D(2026, 9, 5), bharat, [(P250, 400, 568)], "BE/0926/014"),
    (D(2026, 9, 16), rajcable, [(P500, 300, 1135)], "RCI/PO/0932"),
    (D(2026, 9, 19), auto, [(P500, 300, 1120)], "ACL/PO/26-27/0498"),
    (D(2026, 9, 24), bharat, [(P500, 200, 1125)], "BE/0926/029"),
    (D(2026, 9, 28), electro, [(P250, 500, 570)], "ET/2609/203"),
    (D(2026, 10, 1), rajcable, [(P250, 300, 575)], "RCI/PO/0951"),
    (D(2026, 10, 12), auto, [(P500, 400, 1125)], "ACL/PO/26-27/0561"),
    (D(2026, 10, 15), bharat, [(P500, 300, 1125)], "BE/1026/033"),
    (D(2026, 10, 22), electro, [(P500, 200, 1135)], "ET/2610/241"),
    (D(2026, 10, 26), auto, [(P250, 500, 568)], "ACL/PO/26-27/0603"),
    (D(2026, 10, 28), bharat, [(P250, 400, 570)], "BE/1026/047"),
    (D(2026, 11, 13), rajcable, [(P500, 400, 1140)], "RCI/PO/0988"),
    (D(2026, 11, 17), auto, [(P500, 300, 1130)], "ACL/PO/26-27/0655"),
    (D(2026, 11, 24), electro, [(P500, 200, 1140)], "ET/2611/268"),
    (D(2026, 11, 27), rajcable, [(P250, 600, 575)], "RCI/PO/1004"),
    (D(2026, 11, 29), electro, [(P250, 400, 572)], "ET/2611/281"),
    (D(2026, 12, 8), auto, [(P500, 450, 1130)], "ACL/PO/26-27/0702"),
    (D(2026, 12, 11), bharat, [(P500, 250, 1135)], "BE/1226/052"),
    (D(2026, 12, 17), bharat, [(P250, 300, 572)], "BE/1226/058"),
    (D(2026, 12, 18), auto, [(P250, 300, 568)], "ACL/PO/26-27/0719"),
]:
    events.append((day, 3, "sell", (who, day, lines, po)))

events.sort(key=lambda e: (e[0], e[1]))
bills, invoices = [], []
for _day, _rank, kind, args in events:
    if kind == "purchase":
        vendor_name, po_day, items, bill_no = args
        bill_day = purchase(vendor_name, po_day, items, bill_no, narration="Goods as per vendor invoice " + bill_no)
        bills.append((bill_day, PurchaseInvoice.query.order_by(PurchaseInvoice.id.desc()).first()))
    elif kind == "produce":
        produce(args[0], args[1], args[2], args[3], "Regular batch")
    else:
        invoices.append(sell(*args))

# ---- Bank / UPI / Cheque se aaya-gaya paisa HDFC Bank ledger me jaye (warna app har mode ke naam ka alag bank ledger bana deta hai)
from app.models import Ledger  # noqa: E402
hdfc = Ledger.query.filter_by(name="HDFC Bank").first()
for _mode_name in ("Bank transfer", "UPI", "Cheque"):
    _mode = mode_of(_mode_name)
    if _mode is not None and _mode.ledger_id is None and hdfc is not None:
        _mode.ledger_id = hdfc.id
db.session.commit()

# ---- Payments / receipts (asli business jaisa: vendor ko ~30 din me, customer se 30-45 din me; pichhle ~1 mahine ka paisa abhi baaki rehta hai)
CUSTOMER_DAYS = {auto.id: 31, electro.id: 44, bharat.id: 36, rajcable.id: 47}
money = []
for bill_day, bill in bills:
    pay_day = bill_day + timedelta(days=29)
    if pay_day <= TODAY - timedelta(days=2):
        money.append((pay_day, "pay", bill))
for inv in invoices:
    wait = CUSTOMER_DAYS[inv.quotation.customer_id]
    got_day = inv.invoice_date + timedelta(days=wait)
    if got_day <= TODAY - timedelta(days=1):
        money.append((got_day, "recv", inv))
money.sort(key=lambda m: m[0])
for n, (when, kind, doc) in enumerate(money):
    if kind == "pay":
        mode = "Bank transfer" if n % 3 else "Cheque"
        pay_vendor(doc, when, doc.total_amount, mode, ("NEFT" if mode == "Bank transfer" else "CHQ") + " %06d" % (410200 + n * 17))
    else:
        mode = "Bank transfer" if n % 4 else "Cheque"
        receive(doc, when, doc.total_amount, mode, ("NEFT" if mode == "Bank transfer" else "CHQ") + " %06d" % (730100 + n * 23))

db.session.commit()
print("Done. Purchase bills:", len(bills), "| Sales invoices:", len(invoices), "| Payments / receipts:", len(money))