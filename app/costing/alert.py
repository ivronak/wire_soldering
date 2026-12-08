# Point 7 (client meeting 3): "Cost Increase" alert. Pichhle finalise hue mahine ki fixed cost per KG, usse pehle wale finalise mahine se
# limit (Rs per KG, Costing page me badalne layak) se zyada badhi ho to dashboard aur Sales (Quotations) par dikhta hai: "naye quotation me jodo".
# Sirf FIXED cost per KG dekhte hain (material ke Tin / Lead bhav isme nahi). Costing se jude baaki hisaab app/costing/fixed.py me.
from datetime import date

from app.costing.fixed import month_start
from app.extensions import db
from app.models import AppSetting, FixedCostMonth

SETTING_KEY = "cost_alert_per_kg"
DEFAULT_LIMIT = 20.0            # client ne Rs 20-30 per KG kaha tha


def get_limit():
    row = AppSetting.query.filter_by(key=SETTING_KEY).first()
    try:
        return float(row.value) if row is not None and row.value not in (None, "") else DEFAULT_LIMIT
    except ValueError:
        return DEFAULT_LIMIT


def set_limit(value):
    row = AppSetting.query.filter_by(key=SETTING_KEY).first()
    if row is None:
        row = AppSetting(key=SETTING_KEY)
        db.session.add(row)
    row.value = str(round(value, 2))


def _previous_month(day):
    first = month_start(day)
    return date(first.year - (first.month == 1), (first.month - 2) % 12 + 1, 1)


def cost_increase_alert(today=None):
    """Alert dict ya None. Dikhta tab hai jab (1) do finalise hue mahine ho, (2) naya wala pichhla ya chalu mahina ho (purana alert baasi hota hai),
    (3) fixed per-KG limit se zyada badhi ho. 'categories' = jin categories ki rakam badhi (agar dono mahino ki category-wise rakam save hai)."""
    today = today or date.today()
    finals = FixedCostMonth.query.order_by(FixedCostMonth.month_start.desc()).limit(2).all()
    if len(finals) < 2:
        return None
    last, before = finals
    if last.month_start < _previous_month(today):
        return None
    diff = round(last.final_per_kg - before.final_per_kg, 2)
    limit = get_limit()
    if diff <= 0 or diff < limit:
        return None
    before_by_cat = {line.category_id: line.amount for line in before.lines}
    rises = []
    for line in last.lines:
        change = round(line.amount - before_by_cat.get(line.category_id, 0.0), 2)
        if change > 0:
            rises.append({"name": line.category.name, "change": change})
    rises.sort(key=lambda r: r["change"], reverse=True)
    return {"diff": diff, "limit": limit, "per_kg": last.final_per_kg, "before_per_kg": before.final_per_kg,
            "month": last.month_start, "before_month": before.month_start, "categories": rises[:3]}


def alert_text(alert):
    # Ek line ka message (dashboard aur Sales banner dono me wahi)
    text = "Fixed cost went up by ₹%s per KG (₹%s in %s, ₹%s in %s). Add it to new quotations." % (
        format(alert["diff"], ",.2f"), format(alert["before_per_kg"], ",.2f"), alert["before_month"].strftime("%b %Y"),
        format(alert["per_kg"], ",.2f"), alert["month"].strftime("%b %Y"))
    if alert["categories"]:
        text += " Biggest rise: " + ", ".join("%s +₹%s" % (c["name"], format(c["change"], ",.0f")) for c in alert["categories"]) + "."
    return text
