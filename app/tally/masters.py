# Accounts T3: Tally-style Masters screens — Create / Alter / Display for Ledger aur Group, Chart of Accounts list, Voucher Types.
# Logic app/accounts/masters.py me; yahan sirf screens + JSON save. Permission: Display = chart_of_accounts View, Create / Alter = chart_of_accounts Edit (guard_map OVERRIDES).
# Create / Alter form fetch se JSON POST karta hai (galti par Tally jaisa message box, page reload nahi).
from flask import abort, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from app.accounts import masters as M
from app.accounts import party as P
from app.accounts.fy import current_fy
from app.accounts.posting import VOUCHER_TYPES
from app.accounts.statement import dr_cr_text
from app.auth import registry as R
from app.auth import service as auth_service
from app.extensions import db
from app.models import ChartOfAccountsGroup, Ledger, SalesVoucherType, State, Voucher
from app.tally.routes import MASTER_STATUTORY, allowed, menu_items, shell_config, tally_bp


def _json_error(message, status=400):
    return jsonify(success=False, error=message), status


def _balance_text(ledger):
    return dr_cr_text(-ledger.current_balance)       # project: Cr plus; dr_cr_text: Dr plus


def _group_items(groups):
    return [{"id": g.id, "label": g.name, "right": M.NATURE_LABEL.get(g.classification, ""), "nature": g.classification, "party": P.party_kind(g) or ""} for g in groups]


def _party_denied(kind):
    # Tally se vendor / customer banana / badalna = us master ko badalna, isliye uska Edit haq bhi chahiye (sirf Chart of accounts kaafi nahi)
    if kind and not auth_service.user_can(auth_service.current(), P.PARTY_PERMISSION[kind], R.LEVEL_EDIT):
        return _json_error("You need Edit access to %ss to create or change a %s ledger. Ask your admin." % (P.PARTY_LABEL[kind], kind), 403)
    return None


def _menu(title, items, back):
    # items: [(label, url)] ya ("gap",)
    return render_template("tally_menu.html", title=title, items=items, config=shell_config(back=back), back=back)


# ---------------- Create / Alter / Display menus ----------------

@tally_bp.route("/tally/create")
def create_menu():
    items = [("Ledger", url_for("tally.ledger_new")), ("Group", url_for("tally.group_new")), ("Sales Voucher Type", url_for("tally.sales_type_new"))]
    return _menu("Create", items + [("gap",)] + menu_items(MASTER_STATUTORY), url_for("tally.gateway"))


@tally_bp.route("/tally/alter")
def alter_menu():
    items = [("Ledger", url_for("tally.pick_alter", kind="ledger")), ("Group", url_for("tally.pick_alter", kind="group")),
             ("Sales Voucher Type", url_for("tally.pick_alter", kind="salestype"))]
    return _menu("Alter", items + [("gap",)] + menu_items(MASTER_STATUTORY), url_for("tally.gateway"))


@tally_bp.route("/tally/display")
def display_menu():
    # 7.1: asli Tally ka "Chart of Accounts" = masters ki list. Pehle ye "Display" menu tha
    items = [("Ledger", url_for("tally.pick_display", kind="ledger")), ("Group", url_for("tally.pick_display", kind="group")),
             ("Voucher Types", url_for("tally.voucher_types")), ("All Groups and Ledgers", url_for("tally.chart"))]
    return _menu("Chart of Accounts", items + [("gap",)] + menu_items(MASTER_STATUTORY), url_for("tally.gateway"))


# ---------------- Pick list (Select Ledger / Select Group) ----------------

def _pick(kind, mode):
    if kind == "ledger":
        rows = (Ledger.query.join(ChartOfAccountsGroup, Ledger.group_id == ChartOfAccountsGroup.id).order_by(Ledger.name).all())
        items = [{"id": l.id, "label": l.name, "right": l.group.name + ("" if l.is_active else " (inactive)"),
                  "url": url_for("tally.ledger_alter" if mode == "alter" else "tally.ledger_view", ledger_id=l.id)} for l in rows]
        title = "List of Ledgers"
    else:
        rows = M.live_groups().order_by(ChartOfAccountsGroup.name).all()
        items = [{"id": g.id, "label": g.name, "right": M.NATURE_LABEL.get(g.classification, ""),
                  "url": url_for("tally.group_alter" if mode == "alter" else "tally.group_view", group_id=g.id)} for g in rows]
        title = "List of Groups"
    back = url_for("tally.alter_menu" if mode == "alter" else "tally.display_menu")
    heading = "%s %s" % ("Ledger" if kind == "ledger" else "Group", "Alteration" if mode == "alter" else "Display")
    return render_template("tally_pick.html", items=items, title=title, heading=heading, back=back, config=shell_config(back=back))


@tally_bp.route("/tally/alter/<kind>")
def pick_alter(kind):
    if kind == "salestype":
        back = url_for("tally.alter_menu")
        items = [{"id": t.id, "label": t.name, "right": (t.prefix or "INV") + ("" if t.is_active else " (inactive)"),
                  "url": url_for("tally.sales_type_alter", type_id=t.id)} for t in SalesVoucherType.query.order_by(SalesVoucherType.name).all()]
        return render_template("tally_pick.html", items=items, title="List of Sales Voucher Types", heading="Sales Voucher Type Alteration", back=back,
                               config=shell_config(back=back))
    if kind not in ("ledger", "group"):
        return redirect(url_for("tally.alter_menu"))
    return _pick(kind, "alter")


@tally_bp.route("/tally/display/<kind>")
def pick_display(kind):
    if kind not in ("ledger", "group"):
        return redirect(url_for("tally.display_menu"))
    return _pick(kind, "display")


# ---------------- Ledger ----------------

def _ledger_form(mode, ledger=None):
    groups = M.ledger_pickable_groups()
    back = {"create": url_for("tally.create_menu"), "alter": url_for("tally.pick_alter", kind="ledger"),
            "display": url_for("tally.pick_display", kind="ledger")}[mode]
    locked = ledger is not None and ledger.is_system
    kind, record = P.record_of(ledger) if ledger is not None else (None, None)
    if ledger is not None:
        kind = P.party_kind(ledger.group)
    states = State.query.filter(State.is_deleted == False, State.is_active == True).order_by(State.name).all()      # noqa: E712
    config = shell_config(back=back)
    if mode == "create" and request.args.get("popup"):          # voucher ke andar Alt+C: upar ki bar aur F-keys nahi
        config = dict(config, popup=True, keys={})
    return render_template("tally_ledger.html", mode=mode, ledger=ledger, groups=_group_items(groups), back=back, config=config,
                           balance=_balance_text(ledger) if ledger is not None else None, locked=locked,
                           party=kind, record=record,
                           states=[{"id": s.id, "label": s.name, "right": ""} for s in states],
                           reg_types=[{"id": t, "label": t, "right": ""} for t in P.GST_REG_TYPES],
                           opening_only=ledger is not None and ledger.is_system and ledger.system_key in M.OPENING_EDITABLE_SYSTEM_KEYS,
                           group_path=M.group_path(ledger.group) if ledger is not None else "")


@tally_bp.route("/tally/ledger/new")
def ledger_new():
    return _ledger_form("create")


@tally_bp.route("/tally/ledger/<int:ledger_id>")
def ledger_view(ledger_id):
    return _ledger_form("display", db.get_or_404(Ledger, ledger_id))


@tally_bp.route("/tally/ledger/<int:ledger_id>/alter")
def ledger_alter(ledger_id):
    return _ledger_form("alter", db.get_or_404(Ledger, ledger_id))


def _opening_args():
    return request.form.get("opening_amount"), request.form.get("opening_side") or "Dr"


@tally_bp.route("/tally/ledger/new", methods=["POST"])
def ledger_create():
    amount, side = _opening_args()
    group_id = request.form.get("group_id", type=int)
    group = db.session.get(ChartOfAccountsGroup, group_id) if group_id else None
    kind = P.party_kind(group)
    denied = _party_denied(kind)
    if denied:
        return denied
    try:
        ledger = M.create_ledger(request.form.get("name"), group_id, amount, side, gstin=request.form.get("gstin"),
                                 created_by_id=auth_service.actor_id(), details=P.read_details(request.form) if kind else None)
        auth_service.audit("ledger.create", "ledger", ledger.id, {"name": ledger.name, "group": ledger.group.name, "opening": "%s %s" % (amount or 0, side)})
        db.session.commit()
    except (M.MasterError, P.PartyError) as error:
        db.session.rollback()
        return _json_error(str(error))
    message = 'Ledger "%s" created.' % ledger.name
    if kind:
        message = 'Ledger "%s" created. It is also in the %ss list.' % (ledger.name, P.PARTY_LABEL[kind])
    from app.tally.vouchers import _ledger_items            # Alt+C popup ko naya ledger usi shakal me chahiye jaisa voucher screen ki list me
    item = next((i for i in _ledger_items() if i["id"] == ledger.id), None)
    return jsonify(success=True, message=message, redirect=url_for("tally.ledger_new"), ledger=item)


@tally_bp.route("/tally/ledger/<int:ledger_id>/alter", methods=["POST"])
def ledger_update(ledger_id):
    ledger = db.get_or_404(Ledger, ledger_id)
    amount, side = _opening_args()
    kind = P.party_kind(ledger.group)
    denied = _party_denied(kind)
    if denied:
        return denied
    try:
        changes = M.alter_ledger(ledger, request.form.get("name") if not ledger.is_system else None, request.form.get("group_id", type=int) if not ledger.is_system else None,
                                 amount, side, gstin=request.form.get("gstin"), created_by_id=auth_service.actor_id(),
                                 details=P.read_details(request.form) if kind else None)
        auth_service.audit("ledger.alter", "ledger", ledger.id, {"changes": changes})
        db.session.commit()
    except (M.MasterError, P.PartyError) as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message='Ledger "%s" altered.' % ledger.name, redirect=url_for("tally.pick_alter", kind="ledger"))


@tally_bp.route("/tally/ledger/<int:ledger_id>/toggle", methods=["POST"])
def ledger_toggle(ledger_id):
    # Tally ka "Delete" yahan Deactivate / Reactivate (data kabhi hat-ta nahi)
    ledger = db.get_or_404(Ledger, ledger_id)
    denied = _party_denied(P.party_kind(ledger.group))
    if denied:
        return denied
    try:
        if ledger.is_active:
            M.deactivate_ledger(ledger)
        else:
            M.reactivate_ledger(ledger)
        auth_service.audit("ledger.deactivate" if not ledger.is_active else "ledger.reactivate", "ledger", ledger.id, {"name": ledger.name})
        db.session.commit()
    except M.MasterError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message='Ledger "%s" %s.' % (ledger.name, "reactivated" if ledger.is_active else "deactivated"),
                   redirect=url_for("tally.pick_alter", kind="ledger"))


# ---------------- Group ----------------

def _group_form(mode, group=None):
    if group is not None and group.is_deleted:
        abort(404)
    parents = M.live_groups().order_by(ChartOfAccountsGroup.name).all()
    if group is not None:
        blocked = {group.id} | {d.id for d in M.descendants(group)}       # khud ya apne sub-group ke andar nahi
        parents = [p for p in parents if p.id not in blocked]
    back = {"create": url_for("tally.create_menu"), "alter": url_for("tally.pick_alter", kind="group"),
            "display": url_for("tally.pick_display", kind="group")}[mode]
    ledger_count = Ledger.query.filter_by(group_id=group.id).count() if group is not None else 0
    return render_template("tally_group.html", mode=mode, group=group, parents=[{"id": 0, "label": "Primary", "right": ""}] + _group_items(parents),
                           natures=[{"id": k, "label": v, "right": ""} for k, v in M.NATURES], back=back, config=shell_config(back=back),
                           locked=group is not None and group.is_system, ledger_count=ledger_count,
                           parent_name=group.parent.name if group is not None and group.parent else "Primary",
                           nature_name=M.NATURE_LABEL.get(group.classification, "") if group is not None else "")


@tally_bp.route("/tally/group/new")
def group_new():
    return _group_form("create")


@tally_bp.route("/tally/group/<int:group_id>")
def group_view(group_id):
    return _group_form("display", db.get_or_404(ChartOfAccountsGroup, group_id))


@tally_bp.route("/tally/group/<int:group_id>/alter")
def group_alter(group_id):
    return _group_form("alter", db.get_or_404(ChartOfAccountsGroup, group_id))


@tally_bp.route("/tally/group/new", methods=["POST"])
def group_create():
    try:
        group = M.create_group(request.form.get("name"), request.form.get("parent_id", type=int), request.form.get("nature"))
        auth_service.audit("group.create", "group", group.id, {"name": group.name, "under": group.parent.name if group.parent else "Primary", "nature": group.classification})
        db.session.commit()
    except M.MasterError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message='Group "%s" created.' % group.name, redirect=url_for("tally.group_new"))


@tally_bp.route("/tally/group/<int:group_id>/alter", methods=["POST"])
def group_update(group_id):
    group = db.get_or_404(ChartOfAccountsGroup, group_id)
    try:
        changes = M.alter_group(group, request.form.get("name"), request.form.get("parent_id", type=int), request.form.get("nature"))
        auth_service.audit("group.alter", "group", group.id, {"changes": changes})
        db.session.commit()
    except M.MasterError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message='Group "%s" altered.' % group.name, redirect=url_for("tally.pick_alter", kind="group"))


@tally_bp.route("/tally/group/<int:group_id>/delete", methods=["POST"])
def group_delete(group_id):
    group = db.get_or_404(ChartOfAccountsGroup, group_id)
    try:
        if group.is_deleted:
            raise M.MasterError("This group is already deleted.")
        M.delete_group(group)
        auth_service.audit("group.delete", "group", group.id, {"name": group.name})
        db.session.commit()
    except M.MasterError as error:
        db.session.rollback()
        return _json_error(str(error))
    return jsonify(success=True, message='Group "%s" deleted.' % group.name, redirect=url_for("tally.pick_alter", kind="group"))


# ---------------- Chart of Accounts + Voucher Types ----------------

@tally_bp.route("/tally/chart")
def chart():
    groups = M.live_groups().order_by(ChartOfAccountsGroup.id).all()
    by_parent = {}
    for group in groups:
        by_parent.setdefault(group.parent_id, []).append(group)
    ledgers_by_group = {}
    for ledger in Ledger.query.order_by(Ledger.name).all():
        ledgers_by_group.setdefault(ledger.group_id, []).append(ledger)
    rows = []

    def walk(parent_id, depth):
        for group in sorted(by_parent.get(parent_id, []), key=lambda g: g.name.lower()):
            rows.append({"kind": "group", "group": group, "depth": depth, "url": url_for("tally.group_view", group_id=group.id)})
            for ledger in ledgers_by_group.get(group.id, []):
                rows.append({"kind": "ledger", "ledger": ledger, "depth": depth + 1, "url": url_for("tally.ledger_view", ledger_id=ledger.id),
                             "balance": _balance_text(ledger)})
            walk(group.id, depth + 1)

    walk(None, 0)
    back = url_for("tally.display_menu")
    return render_template("tally_chart.html", rows=rows, back=back, config=shell_config(back=back))


@tally_bp.route("/tally/voucher_types")
def voucher_types():
    fy = current_fy()
    counts = dict(db.session.query(Voucher.voucher_type, func.count(Voucher.id)).filter(Voucher.fy == fy, Voucher.status != "Deleted").group_by(Voucher.voucher_type).all())
    last = dict(db.session.query(Voucher.voucher_type, func.max(Voucher.seq)).filter(Voucher.fy == fy).group_by(Voucher.voucher_type).all())
    rows = [{"name": name, "prefix": prefix, "count": counts.get(name, 0), "last": last.get(name) or 0} for name, prefix in VOUCHER_TYPES.items()]
    back = url_for("tally.display_menu")
    return render_template("tally_voucher_types.html", rows=rows, fy=fy, back=back, config=shell_config(back=back))
