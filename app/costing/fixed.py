# Fixed costing ka hisaab (client meeting 2, #1). Routes yahin se hisaab lete hain; production_output/routes.py output post hote hi apply_fixed_cost() chalata hai.
#
# Formula (client): din ka fixed kharcha = mahine ka kharcha / working days;  fixed per KG = din ka kharcha / us din ka total good KG.
# - Mahina shuru: Estimated amount (FixedCostPeriod, effective_from tareekh se). Output record hote waqt wahi rate batch par FREEZE (Approx).
# - Mahine ke end me Final amount: final per KG = final amount / mahine ka total good KG; us mahine ke batch ek baar Approx -> Final.
# - Purane batch ki cost kisi aur wajah se kabhi nahi badalti (naya period sirf aage ki tareekhon par lagta hai).
# - Same din ke kai output (fix_list #9): din ka kharcha ek hi baar baantna hai. Naya output aane (ya cancel hone) par us din ke saare 'Approx' output ek hi
#   common per-KG rate par restate hote hain (restate_day) — 'Final' wale kabhi nahi chhue jaate.
from datetime import date

from app.accounts.fixedcost import sync_day, sync_output
from app.extensions import db
from app.models import FixedCostCategory, FixedCostMonth, FixedCostMonthLine, FixedCostPeriod, ProductionOrder, ProductionOutput


def output_kg(output):
    # Output ka good maal KG me (order unit KG ho to qty hi KG; PCS jaisi unit ho to qty x 1 piece ka weight)
    weight = output.production_order.unit_weight if output.production_order and output.production_order.unit_weight else 1
    return (output.good_qty or 0) * weight


def is_inhouse(output):
    # C16: in-house maal (jaise Flux: output RM store me jaata hai) bikne wala finished product nahi — fixed cost ka hissa nahi leta, KG ginti me nahi aata
    product = output.production_order.product if output.production_order else None
    return bool(product is not None and product.output_rm_id)


def costed_kg(output):
    # Fixed cost jis KG par bantta hai: sirf bikne wala finished product; in-house maal ka 0
    return 0 if is_inhouse(output) else output_kg(output)


def month_start(day):
    return day.replace(day=1)


def period_for(day):
    # Is tareekh par lagu fixed cost: effective_from <= day wali sabse nayi row (same tareekh ho to baad me jodi hui)
    return (FixedCostPeriod.query.filter(FixedCostPeriod.effective_from <= day)
            .order_by(FixedCostPeriod.effective_from.desc(), FixedCostPeriod.id.desc()).first())


def posted_outputs(start, end):
    # [start, end) ke beech ke Posted outputs (cancel hue nahi)
    return (ProductionOutput.query.filter(ProductionOutput.is_deleted == False, ProductionOutput.status == "Posted",
                                          ProductionOutput.output_date >= start, ProductionOutput.output_date < end).all())


def next_month(start):
    return date(start.year + (start.month == 12), start.month % 12 + 1, 1)


def apply_fixed_cost(output):
    """Naye output par fixed cost lagao. Fixed cost set nahi (ya KG zero) ho to kuch nahi (basis khaali = 'Material only')."""
    kg = costed_kg(output)
    output.fixed_cost_per_kg, output.fixed_cost_total, output.fixed_cost_basis = 0, 0, None
    if kg <= 0:
        return
    day = output.output_date
    start = month_start(day)
    final = FixedCostMonth.query.filter_by(month_start=start).first()
    if final:
        per_kg, basis = final.final_per_kg, "Final"        # mahina finalize ho chuka: late entry bhi final rate par
    else:
        period = period_for(day)
        if not period or not period.working_days:
            return
        # Us din ka total good KG (is output samet): din ka kharcha usi par baantta hai
        day_kg = kg + sum(costed_kg(o) for o in posted_outputs(day, date.fromordinal(day.toordinal() + 1)) if o.id != output.id)
        per_kg, basis = (period.monthly_amount / period.working_days) / day_kg, "Approx"
    output.fixed_cost_per_kg = round(per_kg, 4)
    output.fixed_cost_total = round(per_kg * kg, 2)
    output.fixed_cost_basis = basis
    if basis == "Approx":
        restate_day(day)          # us din ke pehle wale Approx output bhi ab din ke total KG ke hisaab se (din ka kharcha do baar nahi lagta)
    sync_day(day)          # accounts: maal ki cost me jo fixed cost judta hai uska voucher (Dr Stock, Cr Fixed Cost Payable)


def restate_day(day):
    """Is din ke saare 'Approx' output ko ek hi common per-KG rate par lao: din ka kharcha / din ka total good KG (fix_list #9, 20 Nov 2026).
    Pehle sirf naya output hissa leta tha aur purana pura din ka kharcha rakhta tha -> din ka total kharcha se zyada. Ab output record ya cancel hone par
    us din ke Approx output dobara baante jaate hain. Final (mahina finalise) aur jo output us waqt bina fixed cost ke bane (basis khaali) — unhe nahi badalte."""
    if FixedCostMonth.query.filter_by(month_start=month_start(day)).first():
        return
    period = period_for(day)
    if not period or not period.working_days:
        return
    outputs = [o for o in posted_outputs(day, date.fromordinal(day.toordinal() + 1)) if costed_kg(o) > 0]
    day_kg = sum(costed_kg(o) for o in outputs)
    if day_kg <= 0:
        return
    per_kg = (period.monthly_amount / period.working_days) / day_kg
    for o in outputs:
        if o.fixed_cost_basis == "Approx":
            o.fixed_cost_per_kg = round(per_kg, 4)
            o.fixed_cost_total = round(per_kg * costed_kg(o), 2)


def active_categories():
    # Form me dikhne wali (chalu) fixed cost categories, order se
    return FixedCostCategory.query.filter_by(is_active=True).order_by(FixedCostCategory.sort_order, FixedCostCategory.id).all()


def carry_forward_lines(start):
    """Is mahine ke form me pehle se bharne ki category-wise rakam {category_id: amount}.
    Pichhla finalize hua mahina (jo `start` se pehle ka ho) agar hai to uski asli rakam; warna is mahine ka estimate; warna khaali (client: har mahine pichhle mahine ki categories aayein)."""
    last = (FixedCostMonth.query.filter(FixedCostMonth.month_start < start).order_by(FixedCostMonth.month_start.desc()).first())
    if last is not None and last.lines:
        return {line.category_id: line.amount for line in last.lines}
    period = period_for(min(date.today(), date.fromordinal(next_month(start).toordinal() - 1)))
    if period is not None and period.lines:
        return {line.category_id: line.amount for line in period.lines}
    return {}


def read_category_amounts(form):
    """Form ke `cat_<id>` fields se {category_id: amount} (sirf chalu categories, 0 ya khaali chhod dete hain). (amounts, error) wapas."""
    amounts = {}
    for cat in active_categories():
        raw = (form.get(f"cat_{cat.id}") or "").strip()
        if not raw:
            continue
        try:
            value = float(raw)
        except ValueError:
            return None, f"Amount for {cat.name} must be a number."
        if value < 0:
            return None, f"Amount for {cat.name} cannot be negative."
        if value > 0:
            amounts[cat.id] = round(value, 2)
    return amounts, None


def finalize_month(start, final_amount, category_amounts=None):
    """Mahina finalize: (True, FixedCostMonth) ya (False, error text). Us mahine ke saare Posted outputs Final rate par ek baar restate.
    category_amounts ({category_id: amount}) ho to final_amount unka total hota hai aur har category ki rakam save hoti hai (agle mahine carry forward ke liye)."""
    if category_amounts:
        final_amount = round(sum(category_amounts.values()), 2)
    if FixedCostMonth.query.filter_by(month_start=start).first():
        return False, "This month is already finalised. A finalised month cannot be changed."
    if start > month_start(date.today()):
        return False, "A month that has not started yet cannot be finalised."
    if final_amount <= 0:
        return False, "Final fixed cost must be greater than zero."
    outputs = posted_outputs(start, next_month(start))
    total_kg = sum(costed_kg(o) for o in outputs)
    if total_kg <= 0:
        return False, "No good output was recorded in this month, so a final cost per KG cannot be worked out."
    per_kg = final_amount / total_kg
    row = FixedCostMonth(month_start=start, final_amount=round(final_amount, 2), total_kg=round(total_kg, 4), final_per_kg=round(per_kg, 4))
    db.session.add(row)
    for category_id, amount in (category_amounts or {}).items():
        db.session.add(FixedCostMonthLine(month=row, category_id=category_id, amount=amount))
    for o in outputs:
        kg = costed_kg(o)
        if kg <= 0:
            continue                # in-house maal par fixed cost nahi lagta
        o.fixed_cost_per_kg = row.final_per_kg
        o.fixed_cost_total = round(row.final_per_kg * kg, 2)
        o.fixed_cost_basis = "Final"
    db.session.flush()
    for o in outputs:
        sync_output(o)          # Final rate se jo farak aaya wahi accounts me jaata hai
    return True, row


def made_qty(output):
    # Good + Review: material value dono par baantti hai (Review maal baad me Approve / Divert hota hai), isliye cost per unit isi se
    return (output.good_qty or 0) + (getattr(output, "review_qty", 0) or 0)


def product_cost_per_unit(output):
    # (material + fixed) / (good + review) qty — order ki unit me. Material = WIP se use hue RM ki value (output.total_value).
    qty = made_qty(output)
    if not qty:
        return 0.0
    return ((output.total_value or 0) + (output.fixed_cost_total or 0)) / qty
