# Point 4 (client meeting 3): packing ab Production me nahi, Dispatch par hoti hai. Saare items ka ek hi "standard box" (20 KG corrugated).
# Yahan: standard box ki setting (kaunsa material + kitne KG), aur challan par "kitne box use hue" likhne par box ka stock ghatana / wapas karna.
# Setting AppSetting table me (koi hardcoded material nahi). Stock ki rows inventory/posting.py ke add_movement se, ref_type "DCBOX".
from app.accounts.autopost import SRC_PACKING, post_packing, reverse_for
from app.auth import service as auth_service
from app.extensions import db
from app.inventory.money import q4, value_for_out
from app.inventory.posting import InventoryError, add_movement, available_lots, balance, reverse_document
from app.models import AppSetting, RawMaterial

RM_KEY = "dispatch_box_rm_id"
KG_KEY = "dispatch_box_kg"
DEFAULT_KG = 20.0            # client: "ek hi standard 20 KG ka corrugated box"
REF_TYPE = "DCBOX"


def _get(key):
    row = AppSetting.query.filter_by(key=key).first()
    return row.value if row is not None and row.value not in (None, "") else None


def _set(key, value):
    row = AppSetting.query.filter_by(key=key).first()
    if row is None:
        row = AppSetting(key=key)
        db.session.add(row)
    row.value = str(value)


def get_box():
    """Standard box: {"rm": RawMaterial ya None, "kg": float}. rm None = abhi set nahi hua."""
    raw = _get(RM_KEY)
    rm = db.session.get(RawMaterial, int(raw)) if raw and raw.isdigit() else None
    if rm is not None and rm.is_deleted:
        rm = None
    try:
        kg = float(_get(KG_KEY)) if _get(KG_KEY) else DEFAULT_KG
    except ValueError:
        kg = DEFAULT_KG
    return {"rm": rm, "kg": kg}


def set_box(raw_material, kg):
    _set(RM_KEY, raw_material.id)
    _set(KG_KEY, round(kg, 2))


def packing_materials():
    # Setting ke dropdown ke liye: "Packing material" tick wale active raw materials (spool, box, patti ...)
    return RawMaterial.query.filter_by(is_packing=True, is_deleted=False).order_by(RawMaterial.name).all()


def box_stock():
    # Standard box ka abhi store me kitna maal hai (saare lots ka jod); setting na ho to None
    box = get_box()
    if box["rm"] is None:
        return None
    return q4(sum(qty for _lot, _store, qty, _value in available_lots(box["rm"].id)))


def set_boxes(challan, boxes):
    """Ready challan par "kitne box use hue" likho. Stock abhi nahi ghatta (wo Dispatch dabane par, use_boxes). Setting na ho ya stock kam ho to
    abhi hi InventoryError, taaki dispatch ke din na atke."""
    boxes = int(boxes or 0)
    challan.boxes_used = boxes or None
    if boxes <= 0:
        return
    box = get_box()
    if box["rm"] is None:
        raise InventoryError("Set the standard box (material and KG per box) on the Dispatch page before entering boxes used.")
    stock = box_stock() or 0
    if boxes > stock + 0.00005:
        raise InventoryError(f"Not enough {box['rm'].name} in stock: {boxes} boxes were entered but only {stock:g} are available.")


def use_boxes(challan):
    """Dispatch dabane par: challan.boxes_used standard box store se nikalo (purana lot pehle, FIFO). Kam ho to InventoryError (caller rollback karta hai)."""
    boxes = int(challan.boxes_used or 0)
    if boxes <= 0:
        return
    box = get_box()
    if box["rm"] is None:
        raise InventoryError("Set the standard box (material and KG per box) on the Dispatch page before dispatching with boxes.")
    need = float(boxes)
    for lot, store, qty, _value in available_lots(box["rm"].id):
        if need <= 0.00005:
            break
        take = q4(min(qty, need))
        on_hand, on_value = balance(lot.id, store.id)
        out_value = value_for_out(on_hand, on_value, take)
        add_movement(lot, store, challan.challan_date, "PACK_OUT", -take, -out_value, REF_TYPE, challan.id, challan.challan_no, lot.id,
                     note=f"Boxes used for dispatch {challan.challan_no}")
        need = q4(need - take)
    if need > 0.00005:
        raise InventoryError(f"Not enough {box['rm'].name} in stock: {boxes} boxes were entered but only {q4(boxes - need):g} are available.")
    post_packing(challan, auth_service.actor_id())          # accounts me bhi: box ka kharcha


def give_back_boxes(challan):
    # Challan cancel: box ka stock wapas (ulti rows) aur kharche ka voucher ulta
    reverse_document(REF_TYPE, challan.id, "Reversal: dispatch challan cancelled")
    reverse_for(SRC_PACKING, challan.id, "Dispatch challan cancelled", created_by_id=auth_service.actor_id())
