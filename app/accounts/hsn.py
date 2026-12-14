# 3.7: HSN code -> GST rate. User apni list bharta hai (code me koi rate likha hua nahi); Product / Raw material form me
# HSN likhte hi rate apne aap chun jaata hai. Purane item aur bane hue bill isse NAHI badalte. Table: hsn_rates.
from app.accounts import gst_rates
from app.models import HsnRate, Product, RawMaterial
from app.production_orders.scheduler import today_ist

LENGTHS = (4, 6, 8)      # HSN 4, 6 ya 8 ank ka


def normal(code):
    return "".join((code or "").split())


def valid(code):
    return code.isdigit() and len(code) in LENGTHS


def entries():
    return HsnRate.query.filter_by(is_deleted=False).order_by(HsnRate.hsn_code).all()


def usable(tax_rate):
    return tax_rate is not None and tax_rate.is_active and not tax_rate.is_deleted


def match(code, by_code):
    """Sabse lambi milti line: pehle 8 ank, phir 6, phir 4."""
    for size in reversed(LENGTHS):
        if len(code) >= size and code[:size] in by_code:
            return by_code[code[:size]]
    return None


def items():
    """Chalu product aur raw material jin par HSN likha hai. Product ka rate aaj wala (3.6 ki tareekh ke saath)."""
    today = today_ist()
    out = []
    for product in Product.query.filter_by(is_deleted=False, is_active=True).order_by(Product.name):
        if normal(product.hsn_code):
            out.append({"kind": "Product", "name": product.name, "hsn": normal(product.hsn_code), "rate": gst_rates.rate_for(product, today)})
    for material in RawMaterial.query.filter_by(is_deleted=False, is_active=True).order_by(RawMaterial.name):
        if normal(material.hsn_code):
            out.append({"kind": "Raw material", "name": material.name, "hsn": normal(material.hsn_code), "rate": material.tax_rate})
    return out


def lookup():
    """Form ke JS ke liye: {"list": {hsn: tax_rate_id}, "items": {hsn: tax_rate_id}}.
    "list" = user ki HSN list. "items" = wo HSN jiske saare item ek hi rate par hain (list me na ho tab kaam aata hai)."""
    listed = {entry.hsn_code: entry.tax_rate_id for entry in entries() if usable(entry.tax_rate)}
    seen = {}
    for item in items():
        if usable(item["rate"]):
            seen.setdefault(item["hsn"], set()).add(item["rate"].id)
    same = {code: ids.pop() for code, ids in seen.items() if len(ids) == 1}
    return {"list": listed, "items": same}
