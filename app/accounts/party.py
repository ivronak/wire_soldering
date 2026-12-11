# Party (Vendor / Customer) ka saajha logic. Tally ka ledger screen (app/tally/masters.py) aur ERP ke Vendors / Customers form
# dono yahin se poochte hain: "ye group party ka hai?", "ye party pehle se hai?", aur Tally se aayi detail yahin se save hoti hai.
# Tables: ledgers (Tally wali detail) + vendors / customers (ERP wali list). Ek party = ek ledger + ek vendor/customer row.
import re

from app.extensions import db
from app.models import ChartOfAccountsGroup, Customer, Ledger, State, Vendor
from app.validators import check_tax_ids

# In do group (aur inke andar ke sub-group) ke ledger party hote hain
PARTY_ROOTS = {"Sundry Creditors": "vendor", "Sundry Debtors": "customer"}
PARTY_MODELS = {"vendor": Vendor, "customer": Customer}
PARTY_LABEL = {"vendor": "Vendor", "customer": "Customer"}
PARTY_PERMISSION = {"vendor": "vendors", "customer": "customers"}      # ERP ka page-permission key
# GST registration ke prakaar sarkari hain (TallyPrime me yahi chaar), isliye master table nahi
GST_REG_TYPES = ("Regular", "Composition", "Unregistered/Consumer", "Unknown")


class PartyError(ValueError):
    """Party ki detail galat hai — message seedha user ko dikha sakte hain."""


def party_kind(group):
    """'vendor' / 'customer' / None. Sub-group (jaise Sundry Creditors ke andar 'Transport') bhi party hai, isliye parent tak chadhte hain."""
    while group is not None:
        if group.name in PARTY_ROOTS:
            return PARTY_ROOTS[group.name]
        group = group.parent
    return None


def is_party_group(group):
    return party_kind(group) is not None


def party_group_ids():
    return [g.id for g in ChartOfAccountsGroup.query.all() if is_party_group(g)]


def record_of(ledger):
    """Is ledger ki Vendor / Customer row: ('vendor', row) ya (None, None)."""
    for kind, model in PARTY_MODELS.items():
        row = model.query.filter_by(ledger_id=ledger.id, is_deleted=False).first()
        if row is not None:
            return kind, row
    return None, None


def _mobile_digits(value):
    # "+91 98765-01000" aur "9876501000" ek hi number hain: aakhri 10 ank milate hain
    return re.sub(r"\D", "", value or "")[-10:]


def duplicate_error(kind, gstin=None, mobile=None, exclude_id=None):
    """Isi prakaar (vendor / customer) me same GSTIN ya mobile ho to message, warna None.
    Vendor aur customer ke beech match chalega: ek hi company se kharid bhi hoti hai aur bikri bhi."""
    model = PARTY_MODELS[kind]
    query = model.query.filter(model.is_deleted == False)      # noqa: E712
    if exclude_id is not None:
        query = query.filter(model.id != exclude_id)
    gstin = (gstin or "").strip().upper()
    if gstin:
        found = query.filter(db.func.upper(model.gstin) == gstin).first()
        if found is not None:
            return "GSTIN %s already belongs to %s %s (%s)." % (gstin, PARTY_LABEL[kind].lower(), found.name, found.code)
    digits = _mobile_digits(mobile)
    if len(digits) == 10:
        for row in query.filter(model.mobile.isnot(None), model.mobile != "").all():
            if _mobile_digits(row.mobile) == digits:
                return "Mobile %s already belongs to %s %s (%s)." % (digits, PARTY_LABEL[kind].lower(), row.name, row.code)
    return None


def name_taken(name, ledger_id=None):
    """Ledger / group ka naam pehle se hai to message (Tally me naam dobara nahi hota)."""
    lowered = " ".join((name or "").split()).lower()
    for ledger in Ledger.query.filter(db.func.lower(Ledger.name) == lowered).all():
        if ledger.id != ledger_id:
            return '"%s" already exists. Enter a different name.' % ledger.name
    group = ChartOfAccountsGroup.query.filter(db.func.lower(ChartOfAccountsGroup.name) == lowered,
                                              ChartOfAccountsGroup.is_deleted == False).first()      # noqa: E712
    if group is not None:
        return '"%s" already exists as a group.' % group.name
    return None


def _text(form, key, limit, label):
    value = " ".join((form.get(key) or "").split())
    if len(value) > limit:
        raise PartyError("%s can be at most %d characters." % (label, limit))
    return value or None


def read_details(form):
    """Tally ledger screen ke party wale khaane padh kar saaf dict lautata hai. Galti par PartyError."""
    d = {
        "mailing_name": _text(form, "mailing_name", 100, "Mailing name"),
        "address": _text(form, "address", 255, "Address"),
        "country": _text(form, "country", 60, "Country"),
        "pincode": _text(form, "pincode", 10, "Pincode"),
        "contact_person": _text(form, "contact_person", 100, "Contact name"),
        "phone": _text(form, "phone", 20, "Phone"),
        "mobile": _text(form, "mobile", 15, "Mobile"),
        "email": _text(form, "email", 100, "E-mail"),
        "bank_account": _text(form, "bank_account", 20, "Account number"),
        "bank_ifsc": (_text(form, "bank_ifsc", 11, "IFSC code") or "").upper() or None,
        "bank_name": _text(form, "bank_name", 100, "Bank name"),
        "gstin": (form.get("gstin") or "").strip().upper() or None,
        "pan": (form.get("pan") or "").strip().upper() or None,
        "gst_reg_type": (form.get("gst_reg_type") or "Regular").strip(),
        "place_of_supply": _text(form, "place_of_supply", 100, "Place of supply"),
        "bill_by_bill": (form.get("bill_by_bill") or "yes") != "no",
    }
    state_id = form.get("state_id")
    state = db.session.get(State, int(state_id)) if str(state_id or "").isdigit() else None
    if state is None or state.is_deleted:
        raise PartyError("Choose the State from the list.")
    d["state_id"] = state.id
    if d["gst_reg_type"] not in GST_REG_TYPES:
        raise PartyError("Choose the registration type from the list.")
    if d["gst_reg_type"] == "Unregistered/Consumer" and d["gstin"]:
        raise PartyError("An unregistered party cannot have a GSTIN. Change the registration type or clear the GSTIN.")
    country = d["country"] or "India"
    d["country"] = country
    if d["pincode"] and country.lower() == "india" and not re.fullmatch(r"[1-9]\d{5}", d["pincode"].replace(" ", "")):
        raise PartyError("Pincode must be 6 digits.")
    if d["mobile"] and len(_mobile_digits(d["mobile"])) != 10:
        raise PartyError("Mobile number must have 10 digits.")
    if d["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
        raise PartyError("E-mail address is not valid.")
    days = (form.get("credit_days") or "").strip()
    if days and (not days.isdigit() or int(days) > 999):
        raise PartyError("Credit period must be a whole number of days between 0 and 999.")
    d["credit_days"] = int(days) if days and d["bill_by_bill"] else None
    if (form.get("has_bank") or "no") == "no":
        d["bank_account"] = d["bank_ifsc"] = d["bank_name"] = None
    return d


# Kaunsa khaana kis table me rehta hai
LEDGER_FIELDS = ("mailing_name", "country", "pincode", "phone", "gst_reg_type", "place_of_supply", "bill_by_bill", "credit_days", "gstin")
RECORD_FIELDS = ("contact_person", "mobile", "email", "address", "state_id", "gstin", "pan", "bank_name", "bank_ifsc", "bank_account")


def save_details(ledger, kind, details):
    """Ledger ke saath uski Vendor / Customer row banata (ya badalta) hai. Return: badle hue khaano ke naam (audit ke liye)."""
    _found_kind, row = record_of(ledger)
    creating = row is None
    tax_error = check_tax_ids(details["gstin"], details["pan"], details["bank_ifsc"],
                              None if creating else row.gstin, None if creating else row.pan, None if creating else row.bank_ifsc)
    if tax_error:
        raise PartyError(tax_error)
    # Duplicate sirf nayi / badli hui value par: purane data ki wajah se baaki khaane badalna band na ho
    gstin_new = details["gstin"] if creating or details["gstin"] != row.gstin else None
    mobile_new = details["mobile"] if creating or _mobile_digits(details["mobile"]) != _mobile_digits(row.mobile) else None
    error = duplicate_error(kind, gstin_new, mobile_new, exclude_id=None if creating else row.id)
    if error:
        raise PartyError(error)

    changes = []
    for field in LEDGER_FIELDS:
        value = details[field]
        if field == "mailing_name" and not value:
            value = ledger.name                               # Tally: mailing name khaali ho to party ka naam
        if getattr(ledger, field) != value:
            changes.append(field)
            setattr(ledger, field, value)

    if creating:
        model = PARTY_MODELS[kind]
        if kind == "vendor":
            from app.vendors.routes import generate_next_vendor_code as next_code      # andar import: vendors.routes khud is file ko use karta hai
        else:
            from app.customers.routes import generate_next_customer_code as next_code
        row = model(code=next_code(), name=ledger.name, ledger_id=ledger.id, state_id=details["state_id"], is_active=True, is_deleted=False)
    elif row.name != ledger.name:
        changes.append("name")
        row.name = ledger.name
    for field in RECORD_FIELDS:
        if getattr(row, field) != details[field]:
            if field not in changes:
                changes.append(field)
            setattr(row, field, details[field])
    if creating:
        db.session.add(row)
    db.session.flush()
    return changes
