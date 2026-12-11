# Accounts T3: Masters ka logic — Group aur Ledger create / alter / deactivate (Tally ke Create / Alter jaisa). Routes app/tally/masters.py me.
# Rules (Tally jaise + hamare niyam):
#   * Naam ledger + group dono me unique (case-insensitive), jaise Tally me.
#   * System group / system ledger (auto-posting inhi par tikti hai): naam / group nahi badalta. Sirf Cash ka opening balance badal sakta hai.
#   * Party ledger (Sundry Debtors / Creditors aur unke sub-group) yahan bhi banta hai: saath me Customer / Vendor ki row banti hai (party.py),
#     isliye wahi party ERP ki list me bhi dikhti hai.
#   * Hard delete nahi: ledger ko Deactivate (is_active = False), wo bhi tab jab balance zero ho. Khaali group ko is_deleted se chhupate hain.
#   * Opening balance voucher se hi likhta hai (Opening voucher). Alter par sirf FARAK ka naya Opening voucher banta hai, purana badalta nahi.
# Sign rule (project): Cr = plus, Dr = minus.
from app.accounts import party as P
from app.accounts.opening import post_opening
from app.accounts.posting import paise
from app.extensions import db
from app.models import ChartOfAccountsGroup, Ledger

NATURES = [("ASSET", "Assets"), ("LIABILITY", "Liabilities"), ("EQUITY", "Capital (Equity)"), ("INCOME", "Income"), ("EXPENSE", "Expenses")]
NATURE_LABEL = dict(NATURES)
OPENING_EDITABLE_SYSTEM_KEYS = ("cash",)


class MasterError(ValueError):
    """Master galat hai (naam doosra hai, system item, balance baaki...) — message seedha user ko dikha sakte hain."""


def signed_opening(amount, side):
    return amount if side == "Cr" else -amount


def _clean_name(name):
    name = " ".join((name or "").split())
    if not name:
        raise MasterError("Name is required.")
    if len(name) > 100:
        raise MasterError("Name can be at most 100 characters.")
    return name


def _check_unique(name, ledger_id=None, group_id=None):
    # Ledger aur group ka naam ek hi namespace me (Tally jaisa). Delete kiya group naam nahi rokta.
    lowered = name.lower()
    for ledger in Ledger.query.filter(db.func.lower(Ledger.name) == lowered).all():
        if ledger.id != ledger_id:
            raise MasterError('"%s" already exists as a ledger.' % ledger.name)
    for group in live_groups().filter(db.func.lower(ChartOfAccountsGroup.name) == lowered).all():
        if group.id != group_id:
            raise MasterError('"%s" already exists as a group.' % group.name)


def live_groups():
    return ChartOfAccountsGroup.query.filter(ChartOfAccountsGroup.is_deleted == False)      # noqa: E712


def _live_group(group_id):
    group = db.session.get(ChartOfAccountsGroup, group_id) if group_id else None
    return None if group is None or group.is_deleted else group


def _amount(value):
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        raise MasterError("Opening balance must be a number.")
    if amount < 0:
        raise MasterError("Opening balance cannot be negative. Choose Dr or Cr instead.")
    if paise(amount) / 100 != round(amount, 2):
        raise MasterError("Opening balance can have at most 2 decimals.")
    return round(amount, 2)


def is_party_ledger(ledger):
    return P.is_party_group(ledger.group)


def descendants(group):
    # group ke saare sub-group (bachche, unke bachche...)
    out, queue = [], [group]
    while queue:
        current = queue.pop()
        for child in live_groups().filter_by(parent_id=current.id).all():
            out.append(child)
            queue.append(child)
    return out


def group_path(group):
    # "Current Assets > Bank Accounts"
    names = []
    while group is not None:
        names.append(group.name)
        group = group.parent
    return " > ".join(reversed(names))


def ledger_pickable_groups():
    return live_groups().order_by(ChartOfAccountsGroup.name).all()


# ---------------- Group ----------------

def create_group(name, parent_id, nature):
    name = _clean_name(name)
    _check_unique(name)
    parent = _live_group(parent_id)
    if parent_id and parent is None:
        raise MasterError("Choose a parent group from the list.")
    if parent is not None:
        nature = parent.classification         # sub-group parent ki nature hi leta hai (Tally jaisa)
    elif nature not in NATURE_LABEL:
        raise MasterError("Choose the nature of the group (Assets, Liabilities, Capital, Income or Expenses).")
    group = ChartOfAccountsGroup(name=name, classification=nature, parent_id=parent.id if parent else None, is_system=False)
    db.session.add(group)
    db.session.flush()
    return group


def alter_group(group, name, parent_id, nature):
    """System group badalta nahi. Parent / nature badalne par sub-groups ki nature bhi saath badalti hai. Return: badlav ki list (audit ke liye)."""
    if group.is_system:
        raise MasterError("This is a predefined group. It cannot be altered.")
    name = _clean_name(name)
    _check_unique(name, group_id=group.id)
    parent = _live_group(parent_id)
    if parent_id and parent is None:
        raise MasterError("Choose a parent group from the list.")
    # Jis group me vendor / customer hain wo party side se bahar (ya doosri side) nahi ja sakta: unki ERP wali row bematlab ho jaati
    old_kind = P.party_kind(group)
    new_kind = P.PARTY_ROOTS.get(name) or P.party_kind(parent)
    if old_kind != new_kind:
        ids = [group.id] + [d.id for d in descendants(group)]
        if Ledger.query.filter(Ledger.group_id.in_(ids)).first() is not None:
            raise MasterError("This group has ledgers in it, so it cannot move into or out of Sundry Creditors / Sundry Debtors.")
    if parent is not None:
        if parent.id == group.id or parent.id in {d.id for d in descendants(group)}:
            raise MasterError("A group cannot be placed under itself or one of its own sub-groups.")
        nature = parent.classification
    elif nature not in NATURE_LABEL:
        raise MasterError("Choose the nature of the group.")
    changes = []
    if name != group.name:
        changes.append("name %s -> %s" % (group.name, name))
    if (parent.id if parent else None) != group.parent_id:
        changes.append("under %s -> %s" % (group_path(group.parent) or "Primary", group_path(parent) or "Primary"))
    if nature != group.classification:
        changes.append("nature %s -> %s" % (group.classification, nature))
        for child in descendants(group):
            child.classification = nature
    group.name, group.parent_id, group.classification = name, parent.id if parent else None, nature
    db.session.flush()
    return changes


# ---------------- Group delete ----------------

def delete_group(group):
    """Sirf apna banaya, khaali group. Row rehti hai (is_deleted), har list se chhup jaati hai."""
    if group.is_system:
        raise MasterError("This is a predefined group. It cannot be deleted.")
    if descendants(group):
        raise MasterError("This group has sub-groups. Delete or move them first.")
    if Ledger.query.filter_by(group_id=group.id).first() is not None:
        raise MasterError("This group has ledgers in it. Move them to another group first.")
    group.is_deleted = True
    db.session.flush()


# ---------------- Ledger ----------------

def _check_ledger_group(group):
    if group is None:
        raise MasterError("Choose the group (Under) from the list.")


def create_ledger(name, group_id, opening_amount, opening_side, gstin=None, created_by_id=None, details=None):
    """details = Tally screen ke party wale khaane (party.read_details). Party group me ye zaroori hain."""
    name = _clean_name(name)
    _check_unique(name)
    group = _live_group(group_id)
    _check_ledger_group(group)
    amount = _amount(opening_amount)
    if opening_side not in ("Dr", "Cr"):
        raise MasterError("Choose Dr or Cr for the opening balance.")
    kind = P.party_kind(group)
    if kind and details is None:
        raise MasterError("Enter the party details for a customer or vendor ledger.")
    gstin = (gstin or "").strip().upper() or None
    ledger = Ledger(name=name, group_id=group.id, opening_balance=amount, opening_balance_type=opening_side, gstin=gstin, is_system=False, is_active=True)
    db.session.add(ledger)
    db.session.flush()
    if kind:
        try:
            P.save_details(ledger, kind, details)
        except P.PartyError as error:
            raise MasterError(str(error))
    post_opening(ledger, signed_opening(amount, opening_side), created_by_id=created_by_id, narration="Opening balance - %s" % name)
    return ledger


def alter_ledger(ledger, name, group_id, opening_amount, opening_side, gstin=None, created_by_id=None, details=None):
    """Return: badlav ki list. Opening balance badla to FARAK ka Opening voucher banta hai."""
    if not ledger.is_active:
        raise MasterError("This ledger is deactivated. Reactivate it first to alter it.")
    changes = []
    if ledger.is_system:
        # Naam / group lock; sirf Cash ka opening balance
        if name is not None and _clean_name(name) != ledger.name or (group_id and int(group_id) != ledger.group_id):
            raise MasterError("This is a system ledger used by auto-posting. Its name and group cannot be changed.")
        if ledger.system_key not in OPENING_EDITABLE_SYSTEM_KEYS:
            raise MasterError("This system ledger cannot be altered.")
    else:
        name = _clean_name(name)
        _check_unique(name, ledger_id=ledger.id)
        group = _live_group(group_id)
        _check_ledger_group(group)
        kind = P.party_kind(ledger.group)
        if P.party_kind(group) != kind:
            if kind:
                raise MasterError("A %s ledger can only be moved to another group under %s." % (kind, "Sundry Creditors" if kind == "vendor" else "Sundry Debtors"))
            raise MasterError("This ledger cannot be moved into Sundry Creditors or Sundry Debtors. Create a new customer or vendor ledger instead.")
        if name != ledger.name:
            changes.append("name %s -> %s" % (ledger.name, name))
        if group.id != ledger.group_id:
            changes.append("group %s -> %s" % (ledger.group.name, group.name))
        if kind and ledger.mailing_name == ledger.name:
            ledger.mailing_name = None                    # mailing name party ke naam jaisa tha: naye naam ke saath wo bhi badle
        ledger.name, ledger.group_id, ledger.group = name, group.id, group
        if kind:
            if details is None:
                raise MasterError("Enter the party details for a customer or vendor ledger.")
            try:
                changes.extend(P.save_details(ledger, kind, details))
            except P.PartyError as error:
                raise MasterError(str(error))
        else:
            gstin = (gstin or "").strip().upper() or None
            if gstin != ledger.gstin:
                changes.append("gstin %s -> %s" % (ledger.gstin or "-", gstin or "-"))
                ledger.gstin = gstin
    amount = _amount(opening_amount)
    if opening_side not in ("Dr", "Cr"):
        raise MasterError("Choose Dr or Cr for the opening balance.")
    delta = signed_opening(amount, opening_side) - signed_opening(ledger.opening_balance or 0, ledger.opening_balance_type)
    if paise(delta) != 0:
        changes.append("opening %s %s -> %s %s" % (ledger.opening_balance, ledger.opening_balance_type, amount, opening_side))
        post_opening(ledger, delta, created_by_id=created_by_id, narration="Opening balance altered - %s" % ledger.name)
    ledger.opening_balance, ledger.opening_balance_type = amount, opening_side
    db.session.flush()
    return changes


def deactivate_ledger(ledger):
    if ledger.is_system:
        raise MasterError("A system ledger cannot be deactivated.")
    if abs(ledger.current_balance) >= 0.005:
        raise MasterError("This ledger still has a balance. Clear it with a voucher before deactivating.")
    _set_active(ledger, False)


def reactivate_ledger(ledger):
    _set_active(ledger, True)


def _set_active(ledger, active):
    # Party ho to ERP ki list wali row bhi saath me band / chalu
    ledger.is_active = active
    _kind, row = P.record_of(ledger)
    if row is not None:
        row.is_active = active
