# SIRF BETA / LOCAL ke liye test data (change 5a "Scrap by stage" dekhne ke liye). LIVE par kabhi mat chalana.
#   ERP_SECRET_KEY=<koi bhi 32+ akshar> venv/bin/python scripts/beta_scrap_test_data.py      (app ke folder se)
# Khaali DB me chhote masters banata hai (KG/PCS, warehouses, 5 stages, Line 1, Tin / Lead / 500G Spool, ek 500G spool product)
# aur ek order (100 PCS x 0.5 KG) app ke routes se chala kar saare stages Done karta hai: Melting 2 KG scrap, Testing & QC 0.96 KG (= 2 spool).
# Output record NAHI karta — order "Ready" tab me rehta hai taaki Record output drawer me stage-wise scrap dikhe.
# Kuch delete nahi karta; jo master pehle se ho use hi le leta hai. Chalane se pehle DB ka backup lo.
import os
import sys
from datetime import date

from werkzeug.datastructures import MultiDict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # app folder (scripts/ ke upar) se "app" import ho

from app import create_app
from app.extensions import db
from app.models import (Branch, Machines, OpeningStock, Product, ProductCategories, ProductionLine, ProductionOrder, ProductPackingItem,
                        ProductRoutingStage, Rack, RawMaterial, RmCategories, State, TaxRate, Unit, User, VariantRecipeItem, Warehouse, WorkStage)
from app.auth.testing import login_client
from app.production_output.posting import leftover_rows

TAG = "Beta test: scrap by stage (5a)"
app = create_app()
ctx = app.app_context()
ctx.push()
today = date.today()


def get_or_add(model, lookup, **extra):
    row = model.query.filter_by(**lookup).first()
    if row is None:
        row = model(**lookup, **extra)
        db.session.add(row)
        db.session.flush()
    return row


if ProductionOrder.query.filter_by(remarks=TAG, is_deleted=False).first():
    sys.exit("Test order already exists.")

state = State.query.first() or get_or_add(State, {"code": "ST-0001"}, name="Gujarat", gst_state_code="24")
kg = get_or_add(Unit, {"code": "KG"}, name="Kilogram", is_base_unit=True)
pcs = get_or_add(Unit, {"code": "PCS"}, name="Pieces")
gst = TaxRate.query.first() or get_or_add(TaxRate, {"code": "GST-18"}, label="GST 18%", rate_percent=18)
branch = Branch.query.first() or get_or_add(Branch, {"name": "Main factory"}, state_id=state.id)
wh = {}
for code, name, wtype in [("WH-RM", "Raw material store", "RM"), ("WH-WIP", "Production floor (WIP)", "WIP"),
                          ("WH-FG", "Finished goods store", "FG"), ("WH-SCRAP", "Scrap yard", "SCRAP")]:
    wh[wtype] = Warehouse.query.filter_by(warehouse_type=wtype, branch_id=branch.id, is_deleted=False).first() or \
        get_or_add(Warehouse, {"code": code}, name=name, warehouse_type=wtype, branch_id=branch.id, location="Factory")
get_or_add(Rack, {"code": "RK-FG-1"}, name="1", warehouse_id=wh["FG"].id)

stages = {}
for i, (name, extra) in enumerate([("Melting & Alloying", {}), ("Wire Drawing", {}), ("Spooling", {"counts_pcs": True}),
                                   ("Testing & QC", {}), ("Packing", {})], start=1):
    stages[name] = WorkStage.query.filter_by(name=name, is_deleted=False).first() or \
        get_or_add(WorkStage, {"code": f"WS-{i:04d}"}, name=name, sort_order=i * 10, **extra)
line = ProductionLine.query.filter_by(is_deleted=False).first() or \
    get_or_add(ProductionLine, {"code": "LINE-1"}, name="Line 1", daily_capacity_kg=1000, handler="Test")
for i, ws in enumerate(stages.values(), start=1):
    if not Machines.query.filter_by(work_stage_id=ws.id, line_id=line.id, is_deleted=False).first():
        get_or_add(Machines, {"code": f"MC-{i:04d}"}, name=f"{ws.name} machine 1", work_stage_id=ws.id, line_id=line.id,
                   capacity_per_hour=100, capacity_unit_id=kg.id, hours_per_day=8)

metals = get_or_add(RmCategories, {"code": "RMC-0001"}, name="Metals", description="Tin, lead")
packing = get_or_add(RmCategories, {"code": "RMC-0002"}, name="Packing", description="Spools, boxes")
tin = get_or_add(RawMaterial, {"code": "RM-0001"}, name="Tin", category_id=metals.id, base_unit_id=kg.id, is_base_metal=True)
lead = get_or_add(RawMaterial, {"code": "RM-0002"}, name="Lead", category_id=metals.id, base_unit_id=kg.id, is_base_metal=True)
spool = get_or_add(RawMaterial, {"code": "RM-0003"}, name="500G Spool", category_id=packing.id, base_unit_id=pcs.id, is_packing=True)

cat = get_or_add(ProductCategories, {"code": "PC-0001"}, name="Soldering Wire", icon="wire")
product = get_or_add(Product, {"code": "PRD-0001"}, name="Solder Wire 60/40 - 500G Spool", category_id=cat.id, base_unit_id=pcs.id,
                     tax_rate_id=gst.id, unit_weight=0.5)
if not product.recipe_items:
    db.session.add(VariantRecipeItem(product_id=product.id, raw_material_id=tin.id, ratio_percent=60, work_stage_id=stages["Melting & Alloying"].id, spare_percent=1))
    db.session.add(VariantRecipeItem(product_id=product.id, raw_material_id=lead.id, ratio_percent=40, work_stage_id=stages["Melting & Alloying"].id, spare_percent=1))
    db.session.add(ProductPackingItem(product_id=product.id, raw_material_id=spool.id, kg_per_pack=0.5, work_stage_id=stages["Spooling"].id, spare_percent=2))
    for ws in stages.values():
        db.session.add(ProductRoutingStage(product_id=product.id, work_stage_id=ws.id))
db.session.commit()
print("masters ok")

user = User.query.filter_by(is_active=True).order_by(User.id).first()
client = login_client(app, user)


def flashes():
    with client.session_transaction() as sess:
        return [m for _c, m in sess.pop("_flashes", [])]


# Opening stock
if not OpeningStock.query.filter_by(remarks=TAG).first():
    data = {"as_of_date": today.isoformat(), "warehouse_id": wh["RM"].id, "remarks": TAG}
    for i, (rm, qty, cost) in enumerate([(tin, 100, 2500), (lead, 80, 220), (spool, 300, 12)]):
        data.update({f"material_id_{i}": rm.id, f"qty_{i}": qty, f"cost_{i}": cost, f"batch_{i}": f"BETA-{rm.code}"})
    client.post("/opening_stock/add", data=data)
    sheet = OpeningStock.query.filter_by(remarks=TAG).first()
    if sheet is not None and sheet.status == "Draft":
        client.post(f"/opening_stock/post/{sheet.id}")
    db.session.expire_all()
    sheet = OpeningStock.query.filter_by(remarks=TAG).first()
    print("opening stock:", sheet.status if sheet else "NOT SAVED", flashes())

# Order: 100 PCS x 0.5 KG on Line 1
form = [("order_date", today.isoformat()), ("product_id", str(product.id)), ("planned_qty", "100"), ("unit_weight", "0.5"),
        ("start_date", today.isoformat()), ("remarks", TAG), ("line_id", str(line.id)), ("made_for", "stock")]
for row in product.routing_stages:
    form += [(f"machines_{row.work_stage_id}", str(m.id)) for m in Machines.query.filter_by(work_stage_id=row.work_stage_id, line_id=line.id, is_deleted=False)]
client.post("/production_orders/add", data=MultiDict(form))
order = ProductionOrder.query.filter_by(remarks=TAG, is_deleted=False).first()
if order is None:
    sys.exit("order not created: " + str(flashes()))
print("order", order.prod_no, order.status, flashes())
for path in (f"/production_orders/release/{order.id}",):
    client.post(path)
db.session.expire_all()
order = db.session.get(ProductionOrder, order.id)
print("after release:", order.status, flashes())

issue = [("production_order_id", str(order.id)), ("issue_date", today.isoformat()), ("issue_action", "post")]
for i, ol in enumerate(order.lines):
    issue += [(f"line_id_{i}", str(ol.id)), (f"qty_{i}", str(round(ol.remaining_qty + ol.allowance_remaining_qty, 4)))]
client.post("/material_issues/add", data=MultiDict(issue))
client.post(f"/production_orders/start/{order.id}", data={"under_reason": "Small test batch", "line_id": str(line.id)})
db.session.expire_all()
order = db.session.get(ProductionOrder, order.id)
print("after issue + start:", order.status, flashes())
if order.status != "In production":
    sys.exit("order did not start")

r = client.post(f"/tour/finish_stages/{order.id}")
print("finish stages:", r.status_code, r.get_json())
db.session.expire_all()
order = db.session.get(ProductionOrder, order.id)

# Stage-wise scrap like the local PROD-2026-006 test: Melting 2 KG saleable, Testing & QC 0.96 KG (= 2 spools of 0.48 KG)
batch_kg = order.planned_qty * order.unit_weight          # 50 KG
flow = {"Melting & Alloying": 2.0, "Testing & QC": 0.96}
qty = batch_kg
for st in sorted(order.stages, key=lambda s: s.sort_order):
    st.qty_in = qty
    scrap = flow.get(st.stage_name, 0)
    st.scrap_qty = scrap
    st.scrap_kind = "Saleable"
    st.qty_out = round(qty - scrap, 4)
    qty = st.qty_out
    st.operator = st.operator or "Test operator"
for ol in order.lines:
    ol.used_qty = 100.0 if ol.is_packing else min(ol.required_qty, ol.issued_qty)
db.session.commit()

# Unused spare back to store (needed before output)
back = [("production_order_id", str(order.id)), ("return_date", today.isoformat()), ("reason", "Unused spare (allowance)")]
i = 0
for order_line, extra in leftover_rows(order):
    left = extra
    for doc in sorted(order.issues, key=lambda d: d.id):
        for il in doc.lines:
            if il.production_order_line_id == order_line.id and il.returnable_qty > 0 and left > 0:
                take = min(il.returnable_qty, left)
                back += [(f"issue_line_id_{i}", str(il.id)), (f"qty_{i}", str(round(take, 4)))]
                i += 1
                left = round(left - take, 4)
if i:
    client.post("/material_issues/return", data=MultiDict(back))
db.session.expire_all()
order = db.session.get(ProductionOrder, order.id)
print("leftover after return:", leftover_rows(order), flashes())
print("stages:", [(s.stage_name, s.status, s.qty_in, s.qty_out, s.scrap_qty) for s in sorted(order.stages, key=lambda s: s.sort_order)])
r = client.get("/production_output?tab=ready")
print("ready page:", r.status_code, order.prod_no in r.get_data(as_text=True))
