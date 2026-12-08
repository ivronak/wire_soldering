# Point 13a (client meeting 3, 1 Dec changes.md #13a): User-wise Performance page, Admin ke liye.
# Har document me 25 Nov se "created_by_id" bharta hai (W1 decision, memory.md) — isi se ginte hain ki kis user ne
# kitna data entry ka kaam kiya. Purani entries (25 Nov se pehle) me created_by_id khaali (NULL) hai, isliye wo
# kisi bhi user ke count me nahi aati — page par note bhi hai, taaki "mera purana kaam kyun nahi dikha" na poochna pade.
# Yahan koi document status (Draft / Cancelled / is_deleted) nahi dekhte — jo bana wo bana, isliye sab gina jata hai
# (cancel karne se "kaam kiya" jhoota nahi ho jata; sirf count/activity hai, approval ka proof nahi).
from datetime import date, timedelta

from flask import Blueprint, render_template, request

from app.extensions import db
from app.models import (
    DeliveryChallan, GRN, InwardQC, MaterialIssue, MaterialReturn, MaterialWriteOff, OpeningStock,
    ProductionOrder, ProductionOutput, PurchaseInvoice, PurchaseOrder, PurchaseReturn, Quotation,
    QuotationRevision, RejectionMemo, SalesInvoice, SalesReceipt, SalesReturn, ScrapPack, StageLabQC,
    StockAdjustment, StockTransfer, User,
)
from app.timeutil import IST_OFFSET, format_ist, ist_now

admin_performance_bp = Blueprint("admin_performance", __name__, url_prefix="/admin/performance", template_folder="templates")

# "Kisne kiya" tracking 25 Nov 2026 se shuru hui (W1 decision) — isse pehle ke document "created_by_id" NULL hain.
TRACKING_FROM = date(2026, 11, 25)

# Dashboard ke column: label -> us category ke saare models. Naya document type jodna ho to yahan ek line.
CATEGORIES = [
    ("Purchase", [PurchaseOrder, GRN, InwardQC, PurchaseInvoice, PurchaseReturn]),
    ("Production", [ProductionOrder, ProductionOutput, MaterialIssue, MaterialReturn, MaterialWriteOff,
                     StockTransfer, StockAdjustment, OpeningStock, StageLabQC, ScrapPack]),
    ("Sales", [Quotation, QuotationRevision, DeliveryChallan, SalesInvoice, SalesReceipt, SalesReturn]),
    ("QC", [RejectionMemo]),
]

DOC_LABELS = {
    PurchaseOrder: "Purchase Orders",
    GRN: "GRNs",
    InwardQC: "Inward QC",
    PurchaseInvoice: "Purchase Invoices",
    PurchaseReturn: "Purchase Returns",
    ProductionOrder: "Production Orders",
    ProductionOutput: "Production Output",
    MaterialIssue: "Material Issues",
    MaterialReturn: "Material Returns",
    MaterialWriteOff: "Material Write-offs",
    StockTransfer: "Stock Transfers",
    StockAdjustment: "Stock Adjustments",
    OpeningStock: "Opening Stock",
    StageLabQC: "Stage Lab QC",
    ScrapPack: "Scrap Packs",
    Quotation: "Quotations",
    QuotationRevision: "Quotation Revisions",
    DeliveryChallan: "Delivery Challans",
    SalesInvoice: "Sales Invoices",
    SalesReceipt: "Sales Receipts",
    SalesReturn: "Sales Returns",
    RejectionMemo: "Rejection Memos",
}

PERIODS = [
    ("all", f"Since {TRACKING_FROM.strftime('%d %b')}"),
    ("month", "This month"),
    ("30d", "Last 30 days"),
    ("7d", "Last 7 days"),
]


def _period_start_utc(period):
    now_ist = ist_now()
    if period == "month":
        start_ist = now_ist.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return start_ist - IST_OFFSET
    if period == "30d":
        start_ist = (now_ist - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start_ist - IST_OFFSET
    if period == "7d":
        start_ist = (now_ist - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start_ist - IST_OFFSET
    return None


def _counts_by_user(model, since_utc=None):
    """{user_id: ginti} — is model ke rows, created_by_id ke hisaab se grouped (NULL = purana data, chhod dete hain)."""
    q = db.session.query(model.created_by_id, db.func.count(model.id)).filter(model.created_by_id.isnot(None))
    if since_utc is not None:
        q = q.filter(model.created_at.isnot(None), model.created_at >= since_utc)
    rows = q.group_by(model.created_by_id).all()
    return {user_id: n for user_id, n in rows}


@admin_performance_bp.route("/")
def performance_page():
    period = (request.args.get("period") or "all").strip()
    if period not in {k for k, _ in PERIODS}:
        period = "all"
    since_utc = _period_start_utc(period)

    users = User.query.filter_by(is_active=True).order_by(User.full_name).all()

    # Har category ke andar ke saare models ka count ek-ek baar nikal ke jod dete hain (user-wise loop ke andar dobara query nahi)
    category_totals = []
    model_counts_by_cat = []
    for label, models in CATEGORIES:
        merged = {}
        per_model = []
        for model in models:
            counts = _counts_by_user(model, since_utc=since_utc)
            per_model.append((DOC_LABELS.get(model, model.__name__), counts))
            for user_id, n in counts.items():
                merged[user_id] = merged.get(user_id, 0) + n
        category_totals.append((label, merged))
        model_counts_by_cat.append((label, per_model))

    rows = []
    for user in users:
        cells = [counts.get(user.id, 0) for _label, counts in category_totals]
        total = sum(cells)
        cats_detail = []
        for idx, (cat_label, per_model) in enumerate(model_counts_by_cat):
            cat_count = cells[idx]
            docs = []
            for doc_name, counts in per_model:
                cnt = counts.get(user.id, 0)
                if cnt > 0:
                    docs.append({"name": doc_name, "count": cnt})
            docs.sort(key=lambda d: (-d["count"], d["name"]))
            cats_detail.append({
                "label": cat_label,
                "count": cat_count,
                "pct": round((cat_count / total) * 100, 1) if total else 0,
                "docs": docs,
            })
        role_name = user.role.name if user.role else "—"
        role_key = user.role.system_key if user.role else ""
        rows.append({
            "user": user,
            "cells": cells,
            "total": total,
            "role_name": role_name,
            "role_key": role_key,
            "detail": {
                "name": user.full_name,
                "code": user.code or "",
                "role": role_name,
                "role_key": role_key,
                "last_login": format_ist(user.last_login_at) if user.last_login_at else "Never",
                "total": total,
                "categories": cats_detail,
            },
        })
    rows.sort(key=lambda r: (-r["total"], r["user"].full_name.lower()))          # sabse zyada kaam karne wala upar

    grand_total = sum(r["total"] for r in rows)
    max_user_total = max((r["total"] for r in rows), default=0)
    for r in rows:
        r["share_pct"] = round((r["total"] / grand_total) * 100, 1) if grand_total else 0
        r["bar_pct"] = round((r["total"] / max_user_total) * 100, 1) if max_user_total else 0

    cat_colors = ["#0B5BEF", "#0E7490", "#6D28D9", "#B45309"]
    category_summary = []
    for idx, (label, counts) in enumerate(category_totals):
        cat_sum = sum(r["cells"][idx] for r in rows)
        category_summary.append({
            "label": label,
            "total": cat_sum,
            "pct": round((cat_sum / grand_total) * 100, 1) if grand_total else 0,
            "color": cat_colors[idx % len(cat_colors)],
        })

    busiest_cat = max(category_summary, key=lambda c: c["total"]) if grand_total else None
    contributors = len([r for r in rows if r["total"] > 0])
    kpi = {
        "total_docs": grand_total,
        "contributors": contributors,
        "total_users": len(rows),
        "contributor_pct": round((contributors / len(rows)) * 100) if rows else 0,
        "top_user": rows[0] if rows and rows[0]["total"] > 0 else None,
        "busiest_cat": busiest_cat,
    }
    roles = sorted({r["role_name"] for r in rows if r["role_name"] != "—"}, key=str.lower)

    return render_template(
        "admin/performance.html",
        active_nav="performance",
        columns=[label for label, _ in category_totals],
        cat_colors=cat_colors,
        category_summary=category_summary,
        rows=rows,
        kpi=kpi,
        roles=roles,
        periods=PERIODS,
        period=period,
        tracking_from=TRACKING_FROM,
    )
