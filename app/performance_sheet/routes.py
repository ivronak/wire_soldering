# Point 1 (client meeting 3): Performance Sheet — har production order ka Expected vs Actual time, aur Melting "Need correction" ka EXTRA time,
# us waqt ke operator / line incharge ke naam ke saath. Naam aur mahine se filter (mahine me kiska kaam sudhra / bigda).
# Judta hai: production_orders (planned_hours, line.handler), production_order_stages (started_at, completed_at, actual_hours, operator),
# stage_lab_qc (correction_hours = Start correction -> Complete correction). Yahan kuch save nahi hota, sirf padhna.
from flask import Blueprint, render_template, request

from app.models import ProductionOrder

performance_sheet_bp = Blueprint("performance_sheet", __name__, template_folder="templates")

DIFF_TOLERANCE_H = 0.05          # itne ghante tak ka farak "on plan" (Routing page ke 0.05 jaisa)


def _operator_names(order):
    # Is order ke stages par jo naam chale. Lab QC wale stage (Melting) ka naam pehle, taaki wahi pehla dikhe
    names = []
    for stage in sorted(order.stages, key=lambda s: (not (s.work_stage and s.work_stage.requires_lab_qc), s.sort_order)):
        if not stage.started_at:
            continue
        name = stage.operator or (stage.operator_user.full_name if stage.operator_user else None)
        if name and name not in names:
            names.append(name)
    return names


def _fmt_dt(dt):
    return dt.strftime("%d %b %Y, %I:%M %p") if dt else ""


def _stage_detail(stage):
    planned = round(stage.planned_hours or 0, 2)
    actual = round(stage.actual_hours, 2) if stage.actual_hours is not None else None
    op = stage.operator or (stage.operator_user.full_name if stage.operator_user else None) or ""
    return {
        "name": stage.stage_name,
        "status": stage.status,
        "operator": op,
        "planned": planned,
        "actual": actual,
        "hold_minutes": round(stage.hold_minutes or 0),
        "diff": round(actual - planned, 2) if actual is not None else None,
        "started_at": _fmt_dt(stage.started_at),
        "completed_at": _fmt_dt(stage.completed_at),
        "requires_lab_qc": bool(stage.work_stage and stage.work_stage.requires_lab_qc),
        "scrap_qty": round(stage.scrap_qty, 2) if stage.scrap_qty else 0,
    }


def _qc_detail(qc):
    tester = qc.tested_by or (qc.tested_by_user.full_name if qc.tested_by_user else None) or ""
    return {
        "stage": qc.stage.stage_name if qc.stage else "",
        "tested_at": _fmt_dt(qc.tested_at),
        "tested_by": tester,
        "result": qc.result,
        "correction_hours": qc.correction_hours,
        "corr_started_at": _fmt_dt(qc.corr_started_at),
        "corr_completed_at": _fmt_dt(qc.corr_completed_at),
        "remarks": qc.remarks or "",
    }


def order_row(order):
    """Ek order ki Performance row (dict), ya None agar koi stage shuru hi nahi hua."""
    started = [s for s in order.stages if s.started_at]
    if not started:
        return None
    done = [s for s in started if s.actual_hours is not None]
    # Expected sirf unhi stages ka jinka actual aa chuka hai, taaki chalte order me aadha actual poore plan se na tole
    expected = round(sum(s.planned_hours or 0 for s in done), 2)
    actual = round(sum(s.actual_hours for s in done), 2)
    qcs = [q for s in order.stages for q in s.lab_qcs]
    extra = round(sum(q.correction_hours or 0 for q in qcs), 2)
    total = round(actual + extra, 2)
    diff = round(total - expected, 2)
    ref = max([s.completed_at or s.started_at for s in started])
    handler = order.line.handler if order.line and order.line.handler else None
    line_name = order.line.name if order.line else None
    operators = _operator_names(order)
    corrections_count = len([q for q in qcs if q.result == "Need correction"])
    hold_minutes = round(sum(s.hold_minutes or 0 for s in started))
    pct_diff = round((diff / expected) * 100, 1) if expected > 0 else None
    status_key = "over" if diff > DIFF_TOLERANCE_H else ("saved" if diff < -DIFF_TOLERANCE_H else "on_plan")
    stages_detail = [_stage_detail(s) for s in order.stages]
    qcs_detail = [_qc_detail(q) for q in sorted(qcs, key=lambda q: (q.tested_at or ref, q.id))]
    product_name = order.product.name if order.product else "—"

    detail = {
        "prod_no": order.prod_no,
        "product": product_name,
        "line": line_name or "",
        "handler": handler or "",
        "operators": operators,
        "date": ref.strftime("%d %b %Y"),
        "finished": order.status == "Completed",
        "expected": expected,
        "actual": actual,
        "extra": extra,
        "total": total,
        "diff": diff,
        "pct_diff": pct_diff,
        "status_key": status_key,
        "hold_minutes": hold_minutes,
        "corrections": corrections_count,
        "stages_done": len(done),
        "stages_total": len(order.stages),
        "stages": stages_detail,
        "qcs": qcs_detail,
    }
    return {
        "order": order, "operators": operators, "handler": handler, "line_name": line_name,
        "expected": expected, "actual": actual, "extra": extra, "total": total, "diff": diff,
        "pct_diff": pct_diff, "status_key": status_key, "hold_minutes": hold_minutes,
        "corrections": corrections_count, "stages_done": len(done), "stages_total": len(order.stages),
        "finished": order.status == "Completed", "date": ref, "month": ref.strftime("%Y-%m"),
        "detail": detail,
    }


@performance_sheet_bp.route("/performance_sheet")
def sheet_page():
    month = (request.args.get("month") or "").strip()
    name = (request.args.get("name") or "").strip()
    orders = (ProductionOrder.query.filter(ProductionOrder.is_deleted == False, ProductionOrder.status.in_(("In production", "Completed")))
              .order_by(ProductionOrder.id.desc()).all())
    rows = [r for r in (order_row(o) for o in orders) if r]

    # Naam dropdown + month pills: filter lagne se pehle ki list, taaki options chhote na ho jayein
    people = sorted({n for r in rows for n in r["operators"] + ([r["handler"]] if r["handler"] else [])}, key=str.lower)
    months_seen = {}
    for r in rows:
        if r["month"] not in months_seen:
            months_seen[r["month"]] = r["date"].strftime("%b %Y")
    month_options = [{"value": k, "label": months_seen[k]} for k in sorted(months_seen.keys(), reverse=True)]

    if month:
        rows = [r for r in rows if r["month"] == month]
    if name:
        rows = [r for r in rows if name in r["operators"] or name == r["handler"]]

    # Kiska kaam kaisa: naam ke hisaab se jod (order har us naam ke saath ginta hai jo us par chala)
    by_person = {}
    for r in rows:
        for person in r["operators"] + ([r["handler"]] if r["handler"] and r["handler"] not in r["operators"] else []):
            p = by_person.setdefault(person, {
                "name": person, "orders": 0, "expected": 0.0, "actual": 0.0,
                "total": 0.0, "extra": 0.0, "over": 0, "on_plan": 0, "saved": 0, "corrections": 0,
            })
            p["orders"] += 1
            p["expected"] += r["expected"]
            p["actual"] += r["actual"]
            p["total"] += r["total"]
            p["extra"] += r["extra"]
            p["corrections"] += r["corrections"]
            p[r["status_key"]] += 1

    people_rows = []
    for p in by_person.values():
        exp = round(p["expected"], 2)
        tot = round(p["total"], 2)
        diff = round(tot - exp, 2)
        on_or_under = p["on_plan"] + p["saved"]
        people_rows.append({
            **p,
            "expected": exp,
            "actual": round(p["actual"], 2),
            "total": tot,
            "extra": round(p["extra"], 2),
            "diff": diff,
            "on_plan_pct": round((on_or_under / p["orders"]) * 100) if p["orders"] else 0,
            "pct_diff": round((diff / exp) * 100, 1) if exp > 0 else None,
        })
    people_rows.sort(key=lambda p: p["name"].lower())

    over_count = len([r for r in rows if r["status_key"] == "over"])
    on_plan_count = len([r for r in rows if r["status_key"] == "on_plan"])
    saved_count = len([r for r in rows if r["status_key"] == "saved"])
    total_expected = round(sum(r["expected"] for r in rows), 2)
    total_actual = round(sum(r["actual"] for r in rows), 2)
    total_extra = round(sum(r["extra"] for r in rows), 2)
    total_hours = round(sum(r["total"] for r in rows), 2)
    kpi = {
        "orders": len(rows),
        "extra": total_extra,
        "over": over_count,
        "on_plan": on_plan_count,
        "saved": saved_count,
        "on_plan_pct": round(((on_plan_count + saved_count) / len(rows)) * 100) if rows else 0,
        "corrections": sum(r["corrections"] for r in rows),
        "total_expected": total_expected,
        "total_actual": total_actual,
        "total_hours": total_hours,
        "net_diff": round(total_hours - total_expected, 2),
        "completed": len([r for r in rows if r["finished"]]),
        "running": len([r for r in rows if not r["finished"]]),
    }
    return render_template("performance_sheet.html", active_nav="performance_sheet", rows=rows, people=people,
                           people_rows=people_rows, kpi=kpi, month=month, name=name, month_options=month_options,
                           tolerance=DIFF_TOLERANCE_H)
