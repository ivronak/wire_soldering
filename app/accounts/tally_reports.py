# Accounts T5: Tally-style reports ka hisaab — Group Summary, Ledger Vouchers, horizontal P&L aur Balance Sheet, Day Book rows.
# Sab sirf voucher_entries se (Ledger.current_balance bhi yahin se). Amount PAISE (integer) me; sign = Dr - Cr (Dr plus).
# Stock: abhi books perpetual hain (purchase = Dr Stock-in-hand, bikri par COGS). Isliye P&L me Opening / Closing stock ki line nahi; Tally-style stock T6 me (memory.md).
from datetime import timedelta

from sqlalchemy import func

from app.accounts import reports as rpt
from app.accounts.manual import CASH_BANK_GROUPS, is_cash_bank
from app.accounts.posting import paise
from app.extensions import db
from app.models import (ChartOfAccountsGroup, Customer, Ledger, PurchaseInvoice, Quotation, SalesInvoice, Vendor, Voucher, VoucherBillRef, VoucherEntry,
                        entry_cents)

DIRECT_EXPENSE_ROOTS = ("Purchase Accounts", "Direct Expenses")
INDIRECT_INCOME_ROOTS = ("Indirect Incomes",)


# ---------------- Group tree ----------------

class Tree:
    """Groups + ledgers ek baar load: parent / children / root-naam / group ke saare ledgers."""

    def __init__(self):
        self.groups = {g.id: g for g in ChartOfAccountsGroup.query.all()}
        self.children = {}
        for g in self.groups.values():
            self.children.setdefault(g.parent_id, []).append(g)
        for kids in self.children.values():
            kids.sort(key=lambda g: g.name.lower())
        self.ledgers = Ledger.query.order_by(Ledger.name).all()
        self.by_group = {}
        for ledger in self.ledgers:
            self.by_group.setdefault(ledger.group_id, []).append(ledger)

    def root(self, group):
        while group.parent_id is not None:
            group = self.groups[group.parent_id]
        return group

    def subtree_ids(self, group_id):
        out, queue = [], [group_id]
        while queue:
            current = queue.pop()
            out.append(current)
            queue.extend(k.id for k in self.children.get(current, []))
        return out

    def subtree_ledgers(self, group_id):
        ids = set(self.subtree_ids(group_id))
        return [l for l in self.ledgers if l.group_id in ids]


def dr_cr_movements(date_from, date_to):
    """{ledger_id: [dr_paise, cr_paise]} un entries ka jo [date_from, date_to] me hain (None = khula)."""
    query = (db.session.query(VoucherEntry.ledger_id, VoucherEntry.side, func.sum(entry_cents())).join(Voucher, Voucher.id == VoucherEntry.voucher_id))
    if date_from is not None:
        query = query.filter(Voucher.voucher_date >= date_from)
    if date_to is not None:
        query = query.filter(Voucher.voucher_date <= date_to)
    out = {}
    for ledger_id, side, total in query.group_by(VoucherEntry.ledger_id, VoucherEntry.side).all():
        pair = out.setdefault(ledger_id, [0, 0])
        pair[0 if side == "Dr" else 1] += int(total or 0)
    return out


def _figures(date_from, date_to):
    """{ledger_id: dict(open, dr, cr, close)} (paise, Dr - Cr). open = date_from se pehle ka sab kuch, dr / cr = period ka, close = open + dr - cr."""
    before = dr_cr_movements(None, date_from - timedelta(days=1)) if date_from is not None else {}
    period = dr_cr_movements(date_from, date_to)
    out = {}
    for ledger_id in set(before) | set(period):
        b, p = before.get(ledger_id, [0, 0]), period.get(ledger_id, [0, 0])
        opening = b[0] - b[1]
        out[ledger_id] = {"open": opening, "dr": p[0], "cr": p[1], "close": opening + p[0] - p[1]}
    return out


def _sum(figs, ledgers):
    total = {"open": 0, "dr": 0, "cr": 0, "close": 0}
    for ledger in ledgers:
        f = figs.get(ledger.id)
        if f:
            for key in total:
                total[key] += f[key]
    return total


def _nonzero(f):
    return bool(f["open"] or f["dr"] or f["cr"] or f["close"])


# ---------------- Trial Balance (primary groups, closing as on date) ----------------

def trial_balance_rows(date_to):
    tree = Tree()
    figs = _figures(None, date_to)
    rows, total_dr, total_cr = [], 0, 0
    for group in tree.children.get(None, []):
        net = _sum(figs, tree.subtree_ledgers(group.id))["close"]
        if net == 0:
            continue
        rows.append({"group": group, "dr": max(net, 0), "cr": max(-net, 0)})
        total_dr += max(net, 0)
        total_cr += max(-net, 0)
    return rows, total_dr, total_cr


# ---------------- Group Summary ----------------

def group_summary(group, date_from, date_to):
    """Group ke sub-groups (rolled up) + seedhe ledgers. Har row: open / dr / cr / close. Zero rows chhupti hain. Return (rows, total)."""
    tree = Tree()
    figs = _figures(date_from, date_to)
    rows = []
    for sub in tree.children.get(group.id, []):
        f = _sum(figs, tree.subtree_ledgers(sub.id))
        if _nonzero(f):
            rows.append(dict(f, kind="group", obj=sub))
    for ledger in tree.by_group.get(group.id, []):
        f = figs.get(ledger.id)
        if f and _nonzero(f):
            rows.append(dict(f, kind="ledger", obj=ledger))
    total = {k: sum(r[k] for r in rows) for k in ("open", "dr", "cr", "close")}
    return rows, total


# ---------------- Ledger Vouchers ----------------

def ledger_vouchers(ledger, date_from, date_to):
    """Return (opening, rows, dr_total, cr_total, closing) paise me. Row: voucher, dr, cr, particulars (doosri taraf ka ledger ya '(as per details)')."""
    opening = 0
    base = db.session.query(VoucherEntry).join(Voucher, Voucher.id == VoucherEntry.voucher_id).filter(VoucherEntry.ledger_id == ledger.id)
    for e in base.filter(Voucher.voucher_date < date_from).all():
        opening += paise(e.amount) if e.side == "Dr" else -paise(e.amount)
    entries = base.filter(Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to).order_by(Voucher.voucher_date, Voucher.id, VoucherEntry.id).all()
    rows, dr_total, cr_total = [], 0, 0
    for e in entries:
        cents = paise(e.amount)
        others = []
        for o in e.voucher.entries:
            if o.ledger_id != ledger.id and o.ledger.name not in others:
                others.append(o.ledger.name)
        rows.append({"voucher": e.voucher, "dr": cents if e.side == "Dr" else 0, "cr": cents if e.side == "Cr" else 0,
                     "particulars": others[0] if len(others) == 1 else ("(as per details)" if others else "")})
        dr_total += cents if e.side == "Dr" else 0
        cr_total += cents if e.side == "Cr" else 0
    return opening, rows, dr_total, cr_total, opening + dr_total - cr_total


# ---------------- 5.3: ledger ke baaki, mahine-wise aur bill-wise ----------------

def ledger_balances(date_to):
    """{ledger_id: Dr - Cr paise} date_to tak — ledger ki naam wali list me baaki rakam ke liye."""
    return {ledger_id: dr - cr for ledger_id, (dr, cr) in dr_cr_movements(None, date_to).items()}


def cash_bank_book(date_to):
    """5.7: Tally ki "Cash/Bank Books". [{group, total, rows: [(ledger, balance)]}] — balance Dr - Cr paise me, date_to tak.
    Group ke andar ke sub-group ke ledger bhi ginte hain. Band (inactive) ledger tabhi aata hai jab us par baaki ho."""
    tree, balances, sections = Tree(), ledger_balances(date_to), []
    by_name = {g.name: g for g in tree.groups.values()}
    for name in CASH_BANK_GROUPS + ("Bank OD A/c",):          # Tally me Bank OD bhi Bank Book me aata hai
        group = by_name.get(name)
        if group is None:
            continue
        rows = [(l, balances.get(l.id, 0)) for l in tree.subtree_ledgers(group.id) if l.is_active or balances.get(l.id, 0)]
        if rows:
            sections.append({"group": group, "rows": rows, "total": sum(cents for _l, cents in rows)})
    return sections


def ledger_monthly(ledger, date_from, date_to):
    """Ledger Monthly Summary. Return (opening, rows, dr_total, cr_total, closing) paise me; har mahine ki row: from, to, label, dr, cr, closing."""
    query = (db.session.query(Voucher.voucher_date, VoucherEntry.side, VoucherEntry.amount).select_from(VoucherEntry)
             .join(Voucher, Voucher.id == VoucherEntry.voucher_id).filter(VoucherEntry.ledger_id == ledger.id, Voucher.voucher_date <= date_to))
    opening, months = 0, {}
    for day, side, amount in query.all():
        cents = paise(amount)
        if day < date_from:
            opening += cents if side == "Dr" else -cents
        else:
            months.setdefault((day.year, day.month), [0, 0])[0 if side == "Dr" else 1] += cents
    rows, running, month_start = [], opening, date_from.replace(day=1)
    while month_start <= date_to:
        next_start = (month_start + timedelta(days=32)).replace(day=1)
        dr, cr = months.get((month_start.year, month_start.month), (0, 0))
        running += dr - cr
        rows.append({"from": max(month_start, date_from), "to": min(next_start - timedelta(days=1), date_to),
                     "label": month_start.strftime("%B %Y"), "dr": dr, "cr": cr, "closing": running})
        month_start = next_start
    return opening, rows, sum(r["dr"] for r in rows), sum(r["cr"] for r in rows), running


def _bill_row(bill_date, ref, note, opening, pending, due, as_on, voucher, is_bill=False):
    return {"date": bill_date, "ref": ref, "note": note, "opening": opening, "pending": pending, "due": due,
            "late": max((as_on - due).days, 0) if due else 0, "voucher": voucher, "is_bill": is_bill}


def ledger_bills(ledger, as_on, balances=None):
    """Party ledger ke baaki bills "as_on" tak (Tally ki Ledger Outstandings). Us tareekh ke baad ke bill, payment aur return nahi ginte.
    Return (rows, balance) paise me, Dr plus / Cr minus. Jo balance kisi bill ya naam wale ref par nahi hai wo aakhri "On Account" line hai,
    isliye rows ka jod hamesha ledger ke balance ke barabar rehta hai."""
    def voucher_of(source_type, source_id):
        return Voucher.query.filter_by(source_type=source_type, source_id=source_id, reverses_voucher_id=None, status="Posted").first()

    def refs_paid(doc):
        return sum(paise(r.amount) for r in doc.bill_refs if r.voucher.status == "Posted" and r.voucher.voucher_date <= as_on)

    rows = []
    for customer in Customer.query.filter_by(ledger_id=ledger.id, is_deleted=False).all():
        invoices = (SalesInvoice.query.join(Quotation, Quotation.id == SalesInvoice.quotation_id)
                    .filter(Quotation.customer_id == customer.id, SalesInvoice.status == "Posted", SalesInvoice.is_deleted == False,      # noqa: E712
                            SalesInvoice.invoice_date <= as_on).all())
        for inv in invoices:
            received = sum(paise(a.amount) for a in inv.allocations if a.receipt and a.receipt.status == "Posted" and a.receipt.receipt_date <= as_on)
            returned = sum(paise(r.total_amount) for r in inv.returns if r.status == "Posted" and not r.is_deleted and r.return_date <= as_on)
            pending = paise(inv.total_amount) - received - refs_paid(inv) - returned
            if pending > 0:
                rows.append(_bill_row(inv.invoice_date, inv.invoice_no, "", paise(inv.total_amount), pending, inv.due_on, as_on,
                                      voucher_of("sales_invoice", inv.id), is_bill=True))
    for vendor in Vendor.query.filter_by(ledger_id=ledger.id, is_deleted=False).all():
        bills = PurchaseInvoice.query.filter(PurchaseInvoice.vendor_id == vendor.id, PurchaseInvoice.status == "Posted",
                                             PurchaseInvoice.is_deleted == False, PurchaseInvoice.invoice_date <= as_on).all()      # noqa: E712
        for bill in bills:
            paid = sum(paise(a.amount) for a in bill.payment_allocations if a.payment and a.payment.status == "Posted" and a.payment.payment_date <= as_on)
            returned = sum(paise(r.total_amount) for r in bill.returns if r.status == "Posted" and r.return_date <= as_on)
            pending = paise(bill.total_amount) - paid - refs_paid(bill) - returned
            if pending > 0:      # vendor ka bill hume dena hai: Cr (minus)
                rows.append(_bill_row(bill.invoice_date, bill.vendor_invoice_no or bill.pi_no, bill.pi_no if bill.vendor_invoice_no else "",
                                      -paise(bill.total_amount), -pending, bill.due_on, as_on, voucher_of("purchase_invoice", bill.id), is_bill=True))
    named = (VoucherBillRef.query.join(Voucher, Voucher.id == VoucherBillRef.voucher_id)
             .filter(VoucherBillRef.ledger_id == ledger.id, VoucherBillRef.ref_type.in_(("New Ref", "Advance")),
                     Voucher.status == "Posted", Voucher.voucher_date <= as_on).all())
    for ref in named:
        side = next((e.side for e in ref.voucher.entries if e.ledger_id == ledger.id), "Cr")
        cents = paise(ref.amount) if side == "Dr" else -paise(ref.amount)
        rows.append(_bill_row(ref.voucher.voucher_date, ref.ref_name, ref.ref_type, cents, cents, ref.due_date, as_on, ref.voucher))
    rows.sort(key=lambda r: (r["date"], r["ref"]))

    balance = (ledger_balances(as_on) if balances is None else balances).get(ledger.id, 0)
    rest = balance - sum(r["pending"] for r in rows)
    if rest:
        rows.append(_bill_row(None, "On Account", "", None, rest, None, as_on, None))
    return rows, balance


# ---------------- Day Book ----------------

PARTY_AMOUNT_TYPES = ("Sales", "Credit note", "Purchase", "Debit note")


def day_book_rows(date_from, date_to, vtype=None, limit=1000, verified=None):
    query = Voucher.query.filter(Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to, Voucher.status != "Deleted")
    if vtype:
        query = query.filter(Voucher.voucher_type == vtype)
    if verified == "yes":                                   # 8.3: verify ka filter. "no" = jo abhi check hona baaki hai (chalu asli voucher)
        query = query.filter(Voucher.verified_at.isnot(None))
    elif verified == "no":
        query = query.filter(Voucher.verified_at.is_(None), Voucher.status == "Posted", Voucher.reverses_voucher_id.is_(None))
    total = query.count()
    rows = []
    for v in query.order_by(Voucher.voucher_date, Voucher.id).limit(limit).all():
        # Particulars: cash / bank ke alawa pehli line (Payment / Receipt me party); sab cash / bank ho to pehli Dr line
        main = next((e for e in v.entries if not is_cash_bank(e.ledger)), None) or next((e for e in v.entries if e.side == "Dr"), None) or (v.entries[0] if v.entries else None)
        # Sales / Purchase / note me Tally party ki raqam dikhata hai. Voucher ka poora total galat dikhega: Sales voucher me maal ki laagat (COGS)
        # wali lines bhi hoti hain, isliye total bill se bada nikalta hai. Baaki vouchers me poora total hi sahi hai.
        if main is not None and v.voucher_type in PARTY_AMOUNT_TYPES:
            cents = paise(main.amount)
        else:
            cents = paise(v.total_amount)
        rows.append({"voucher": v, "particulars": main.ledger.name if main else "", "more": len({e.ledger_id for e in v.entries}) > 2,
                     "dr": cents if main is not None and main.side == "Dr" else 0, "cr": cents if main is not None and main.side == "Cr" else 0})
    return rows, total


# ---------------- Profit & Loss (horizontal) ----------------

def _side_rows(tree, figs, root_names_filter, sign):
    """Un primary groups ki rows jinka root-naam filter me aata hai: [(group_row, [ledger_rows])]; amount sign (+1 Dr natural, -1 Cr natural) se plus."""
    out = []
    for root in tree.children.get(None, []):
        if not root_names_filter(root):
            continue
        ledger_rows = []
        for ledger in tree.subtree_ledgers(root.id):
            f = figs.get(ledger.id)
            amount = sign * (f["dr"] - f["cr"]) if f else 0
            if amount:
                ledger_rows.append({"ledger": ledger, "amount": amount})
        total = sum(r["amount"] for r in ledger_rows)
        if ledger_rows:
            out.append({"group": root, "amount": total, "ledgers": ledger_rows})
    return out


def profit_loss(date_from, date_to):
    """Tally jaisa do-taraf P&L. Return dict: left1 / right1 (Trading), left2 / right2 (P&L), totals, gross, net. Sab paise me."""
    tree = Tree()
    figs = _figures(date_from, date_to)
    expense_direct = _side_rows(tree, figs, lambda g: g.classification == "EXPENSE" and g.name in DIRECT_EXPENSE_ROOTS, 1)
    income_direct = _side_rows(tree, figs, lambda g: g.classification == "INCOME" and g.name not in INDIRECT_INCOME_ROOTS, -1)
    expense_ind = _side_rows(tree, figs, lambda g: g.classification == "EXPENSE" and g.name not in DIRECT_EXPENSE_ROOTS, 1)
    income_ind = _side_rows(tree, figs, lambda g: g.classification == "INCOME" and g.name in INDIRECT_INCOME_ROOTS, -1)
    t = lambda rows: sum(r["amount"] for r in rows)
    gross = t(income_direct) - t(expense_direct)                    # + = Gross Profit, - = Gross Loss
    net = gross + t(income_ind) - t(expense_ind)
    left1, right1 = list(expense_direct), list(income_direct)
    if gross >= 0:
        left1.append({"special": "Gross Profit c/o", "amount": gross})
    else:
        right1.append({"special": "Gross Loss c/o", "amount": -gross})
    left2, right2 = list(expense_ind), list(income_ind)
    if gross >= 0:
        right2.insert(0, {"special": "Gross Profit b/f", "amount": gross})
    else:
        left2.insert(0, {"special": "Gross Loss b/f", "amount": -gross})
    if net >= 0:
        left2.append({"special": "Nett Profit", "amount": net})
    else:
        right2.append({"special": "Nett Loss", "amount": -net})
    pl_total = sum(r["amount"] for r in left2)
    return {"left1": left1, "right1": right1, "total1": max(sum(r["amount"] for r in left1), sum(r["amount"] for r in right1)),
            "left2": left2, "right2": right2, "total2": max(pl_total, sum(r["amount"] for r in right2)), "gross": gross, "net": net}


# ---------------- Balance Sheet (horizontal) ----------------

BS_CLOSED = ("Stock-in-hand",)          # Detailed view me bhi band rehta hai (client: stock band rahe)


def _bs_lines(tree, figs, group, sign, detail, level=1):
    """Group ke andar ki lines: pehle sub-groups, fir seedhe ledger. detail (Alt+F1) = sub-group ke andar ke ledger bhi (har party, bank, loan)."""
    lines = []
    for sub in tree.children.get(group.id, []):
        amount = sign * _sum(figs, tree.subtree_ledgers(sub.id))["close"]
        inside = _bs_lines(tree, figs, sub, sign, detail, level + 1) if detail and sub.name not in BS_CLOSED else []
        # Jod 0 ho par andar party ho (ek se lena, ek ko dena) to bhi detail me dikhe
        if amount or inside:
            lines.append({"group": sub, "amount": amount, "level": level})
            lines.extend(inside)
    # Primary group me seedhe pade ledger ki line hamesha chahiye, warna neeche ka jod upar se nahi milta
    if level == 1 or detail:
        for ledger in tree.by_group.get(group.id, []):
            f = figs.get(ledger.id)
            if f and f["close"]:
                lines.append({"ledger": ledger, "amount": sign * f["close"], "level": level})
    return lines


def balance_sheet(date_to, detail=False, year_start=None):
    """Left: Capital + Liabilities + Profit & Loss A/c; right: Assets. Primary groups, har ke neeche sub-groups (italic). Difference hamesha 0.
    detail=True: sab ledger khule, aur P&L A/c ka Opening Balance (year_start se pehle) / Current Period alag."""
    tree = Tree()
    figs = _figures(None, date_to)
    liabilities, assets = [], []
    for root in tree.children.get(None, []):
        if root.classification not in ("ASSET", "LIABILITY", "EQUITY"):
            continue
        sign = 1 if root.classification == "ASSET" else -1
        net = sign * _sum(figs, tree.subtree_ledgers(root.id))["close"]
        lines = _bs_lines(tree, figs, root, sign, detail)
        if net == 0 and not (detail and lines):
            continue
        (assets if root.classification == "ASSET" else liabilities).append({"group": root, "amount": net, "lines": lines})
    net_profit = rpt.profit_loss(None, date_to)["net"]      # ab tak ka poora profit, paise me (nahi to Assets = Liabilities nahi milta)
    left_total = sum(r["amount"] for r in liabilities) + net_profit
    right_total = sum(r["amount"] for r in assets)
    opening = rpt.profit_loss(None, year_start - timedelta(days=1))["net"] if detail and year_start else 0
    return {"liabilities": liabilities, "assets": assets, "profit": net_profit, "left_total": left_total, "right_total": right_total,
            "difference": right_total - left_total, "profit_opening": opening, "profit_current": net_profit - opening}


# ---------------- 8.5: Cash Flow, Funds Flow aur Ratio Analysis (asli TallyPrime jaisa, laptop par dekh kar) ----------------

def _month_starts(date_from, date_to):
    """date_from se date_to tak har mahine ki (start, end) tareekh; pehle aur aakhri mahine period ke hisaab se kate hue."""
    out, cursor = [], date_from.replace(day=1)
    while cursor <= date_to:
        nxt = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        out.append((max(cursor, date_from), min(nxt - timedelta(days=1), date_to)))
        cursor = nxt
    return out


def _cash_ledger_ids(tree):
    """Cash-in-hand aur Bank Accounts (aur unke sub-group) ke ledger id."""
    group_ids = set()
    for g in tree.groups.values():
        if g.name in CASH_BANK_GROUPS:
            group_ids.update(tree.subtree_ids(g.id))
    return {l.id for l in tree.ledgers if l.group_id in group_ids}


def _voucher_cash_net(ids, date_from, date_to):
    """{voucher_id: [date, Dr - Cr]} sirf cash / bank ledger ka, jin voucher ka net zero nahi. Net + = paisa aaya, - = gaya.
    Ek voucher ke andar net dekhte hain, isliye Contra (cash se bank) na aamad banta hai na kharch."""
    out = {}
    if not ids:
        return out
    query = (db.session.query(Voucher.id, Voucher.voucher_date, VoucherEntry.side, func.sum(entry_cents()))
             .join(VoucherEntry, VoucherEntry.voucher_id == Voucher.id)
             .filter(VoucherEntry.ledger_id.in_(ids), Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to)
             .group_by(Voucher.id, Voucher.voucher_date, VoucherEntry.side))
    for voucher_id, voucher_date, side, total in query.all():
        slot = out.setdefault(voucher_id, [voucher_date, 0])
        slot[1] += int(total or 0) if side == "Dr" else -int(total or 0)
    return {k: v for k, v in out.items() if v[1]}


def cash_flow(date_from, date_to):
    """Tally ka Cash Flow: mahine-wise Inflow / Outflow / Nett Flow (Cash-in-hand + Bank Accounts). Return (months, totals), paise me."""
    tree = Tree()
    nets = _voucher_cash_net(_cash_ledger_ids(tree), date_from, date_to)
    months = []
    for start, end in _month_starts(date_from, date_to):
        inflow = sum(net for d, net in nets.values() if start <= d <= end and net > 0)
        outflow = sum(-net for d, net in nets.values() if start <= d <= end and net < 0)
        months.append({"start": start, "end": end, "inflow": inflow, "outflow": outflow, "net": inflow - outflow})
    totals = {"inflow": sum(m["inflow"] for m in months), "outflow": sum(m["outflow"] for m in months)}
    totals["net"] = totals["inflow"] - totals["outflow"]
    return months, totals


def cash_flow_summary(date_from, date_to):
    """Tally ka Cash Flow Summary (mahine par Enter): paisa kis primary group se aaya (Inflow) aur kis group ko gaya (Outflow).
    Voucher ke cash / bank ke baahar wale ledger ko unke primary group me jodte hain; har voucher me jod = uska cash net."""
    tree = Tree()
    ids = _cash_ledger_ids(tree)
    nets = _voucher_cash_net(ids, date_from, date_to)
    group_of = {l.id: l.group_id for l in tree.ledgers}
    inflow, outflow = {}, {}
    if nets:
        query = (db.session.query(VoucherEntry.voucher_id, VoucherEntry.ledger_id, VoucherEntry.side, entry_cents())
                 .join(Voucher, Voucher.id == VoucherEntry.voucher_id)
                 .filter(Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to))
        for voucher_id, ledger_id, side, cents in query.all():
            slot = nets.get(voucher_id)
            if slot is None or ledger_id in ids:
                continue
            name = tree.root(tree.groups[group_of[ledger_id]]).name
            cents = int(cents or 0)             # entry_cents() pehle se paise me hai, dobara paise() nahi
            if slot[1] > 0:                     # paisa aaya: samne wali taraf Cr
                inflow[name] = inflow.get(name, 0) + (cents if side == "Cr" else -cents)
            else:                               # paisa gaya: samne wali taraf Dr
                outflow[name] = outflow.get(name, 0) + (cents if side == "Dr" else -cents)
    listing = lambda d: sorted(((k, v) for k, v in d.items() if v), key=lambda kv: (-kv[1], kv[0]))
    inflow_rows, outflow_rows = listing(inflow), listing(outflow)
    inflow_total, outflow_total = sum(v for _k, v in inflow_rows), sum(v for _k, v in outflow_rows)
    return {"inflow": inflow_rows, "outflow": outflow_rows, "inflow_total": inflow_total, "outflow_total": outflow_total, "nett": inflow_total - outflow_total}


def funds_flow(date_from, date_to):
    """Tally ka Funds Flow: mahine-wise Working Capital (Current Assets - Current Liabilities) Opening / Closing aur uska farak.
    Working Capital Dr - Cr me (Dr plus). Return (months, totals), paise me."""
    tree = Tree()
    roots = [g for g in tree.groups.values() if g.name in ("Current Assets", "Current Liabilities")]

    def working_capital(as_on):
        figs = _figures(None, as_on)
        return sum(_sum(figs, tree.subtree_ledgers(g.id))["close"] for g in roots)

    opening = working_capital(date_from - timedelta(days=1))
    # Asli Tally me jis mahine koi voucher nahi hota wahan Opening / Closing / Funds Flow teeno khali dikhte hain (laptop par dekha)
    voucher_days = [d for d, in db.session.query(Voucher.voucher_date).filter(Voucher.voucher_date >= date_from, Voucher.voucher_date <= date_to).distinct()]
    months = []
    for start, end in _month_starts(date_from, date_to):
        close = working_capital(end)
        has_vouchers = any(start <= d <= end for d in voucher_days)
        months.append({"start": start, "end": end, "open": opening, "close": close, "flow": close - opening, "blank": not has_vouchers})
        opening = close
    first = months[0]["open"] if months else 0
    last = months[-1]["close"] if months else 0
    return months, {"open": first, "close": last, "flow": last - first}


def _ratio(a, b):
    """a / b; b zero ho to 0.0 (asli Tally me jaise Inventory Turnover 0.00 dikhta hai jab closing stock nahi)."""
    return 0.0 if not b else a / float(b)


def ratio_analysis(date_from, date_to, today):
    """Tally ke Ratio Analysis jaisa. Balance Sheet ke aankde date_to tak, P&L ke aankde date_from..date_to.
    Return dict: groups (Principal Groups, har ek: label / amount (Dr - Cr paise) ya number / due (paise) / link) aur
    ratios (Principal Ratios: label / value / unit / note). value None = hisaab nahi ho sakta (jaise bikri zero)."""
    tree = Tree()
    figs = _figures(None, date_to)
    period = _figures(date_from, date_to)
    by_name = {}
    for g in tree.groups.values():
        by_name.setdefault(g.name, g)

    def closing(name):                     # date_to tak ka balance, Dr - Cr
        g = by_name.get(name)
        return _sum(figs, tree.subtree_ledgers(g.id))["close"] if g else 0

    def moved(name):                       # sirf period ki hilchal, Dr - Cr
        g = by_name.get(name)
        if not g:
            return 0
        t = _sum(period, tree.subtree_ledgers(g.id))
        return t["dr"] - t["cr"]

    def gid(name):
        return by_name[name].id if name in by_name else None

    working_capital = closing("Current Assets") + closing("Current Liabilities")       # Dr plus
    cur_assets, cur_liab = closing("Current Assets"), -closing("Current Liabilities")
    stock, debtors, creditors = closing("Stock-in-hand"), closing("Sundry Debtors"), -closing("Sundry Creditors")
    loans = -closing("Loans")
    profit_to_date = rpt.profit_loss(None, date_to)["net"]
    equity = -closing("Capital Account") + profit_to_date
    sales, purchases = -moved("Sales Accounts"), moved("Purchase Accounts")
    direct_exp, indirect_exp = moved("Direct Expenses"), moved("Indirect Expenses")
    pl = profit_loss(date_from, date_to)
    net, gross = pl["net"], pl["gross"]
    days = (date_to - date_from).days + 1
    pct = lambda a, b: 0.0 if not b else a * 100.0 / b
    # "(due till today)": wo pending bill jinki due date aaj tak nikal chuki (Receivables / Payables ki late wali buckets)
    on = min(date_to, today)
    late = lambda totals: sum(v for k, v in totals.items() if k not in ("net", "current"))
    debtors_due = late(outstanding("receivable", on)[1])
    creditors_due = late(outstanding("payable", on)[1])
    groups = [
        {"label": "Working Capital", "note": "(Current Assets-Current Liabilities)", "amount": working_capital, "to": "funds_flow"},
        {"label": "Cash-in-Hand", "amount": closing("Cash-in-hand")},
        {"label": "Bank Accounts", "amount": closing("Bank Accounts")},
        {"label": "Bank OD A/c", "amount": closing("Bank OD A/c")},
        {"label": "Sundry Debtors", "amount": debtors, "due": debtors_due, "group_id": gid("Sundry Debtors")},
        {"label": "Sundry Creditors", "amount": -creditors, "due": -creditors_due, "group_id": gid("Sundry Creditors")},
        {"label": "Sales Accounts", "amount": -sales},
        {"label": "Purchase Accounts", "amount": purchases},
        {"label": "Stock-in-Hand", "amount": stock},
        {"label": "Nett Profit", "amount": -net},
        {"label": "Wkg. Capital Turnover", "note": "(Sales Accounts / Working Capital)", "number": _ratio(sales, working_capital)},
        {"label": "Inventory Turnover", "note": "(Sales Accounts / Closing Stock)", "number": _ratio(sales, stock)},
    ]
    ratios = [
        {"label": "Current Ratio", "note": "(Current Assets : Current Liabilities)", "value": _ratio(cur_assets, cur_liab), "unit": ": 1", "to": "balance_sheet"},
        {"label": "Quick Ratio", "note": "(Current Assets-Stock-in-Hand : Current Liabilities)", "value": _ratio(cur_assets - stock, cur_liab), "unit": ": 1"},
        {"label": "Debt/Equity Ratio", "note": "(Loans (Liability) : Capital Account + Nett Profit)", "value": _ratio(loans, equity), "unit": ": 1"},
        {"label": "Gross Profit %", "value": pct(gross, sales), "unit": "%"},
        {"label": "Nett Profit %", "value": pct(net, sales), "unit": "%"},
        {"label": "Operating Cost %", "note": "(as percentage of Sales Accounts)", "value": pct(purchases + direct_exp + indirect_exp, sales), "unit": "%"},
        {"label": "Recv. Turnover in days", "note": "(payment performance of Debtors)", "value": 0.0 if not sales else debtors * days / float(sales), "unit": "days"},
        {"label": "Return on Investment %", "note": "(Nett Profit / Capital Account + Nett Profit )", "value": pct(net, equity), "unit": "%"},
        {"label": "Return on Wkg. Capital %", "note": "(Nett Profit / Working Capital) %", "value": pct(net, working_capital), "unit": "%"},
    ]
    return {"groups": groups, "ratios": ratios, "days": days}


# ---------------- Formatting ----------------

def inr(cents, blank_zero=False):
    """Paise -> '1,23,456.78' (Indian grouping, Tally jaisa)."""
    if cents == 0 and blank_zero:
        return ""
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    whole, frac = divmod(cents, 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return "%s%s.%02d" % (sign, s, frac)


def dr_cr(cents):
    # Dr - Cr paise -> "1,000.00 Dr" / "Cr"
    if cents == 0:
        return "0.00"
    return "%s %s" % (inr(abs(cents)), "Dr" if cents > 0 else "Cr")


# ---------------- Outstandings (Receivables / Payables) ----------------

def outstanding(kind, as_on):
    """Bills Receivable / Payable "as_on" tak. kind = 'receivable' | 'payable'.
    Har party ledger ke ledger_bills() se banta hai, isliye Ledger ka F5 aur ye report ek hi hisaab dete hain, aur purana saal chunne par
    baad ke payment nahi ginte. (ERP ke apne Receivables / Payables page app/aging aur app/payables alag hain, unhe nahi chheda.)
    Return (parties, totals). Party: ledger, rows (bill-wise, paise me Dr plus / Cr minus), net aur current / b1..b4 (hume lena / dena = plus)."""
    from app.accounts.party import party_kind
    from app.aging.aging import BUCKETS, bucket_of

    wanted, sign = ("customer", 1) if kind == "receivable" else ("vendor", -1)
    model = Customer if wanted == "customer" else Vendor
    linked = {ledger_id for ledger_id, in db.session.query(model.ledger_id).filter(model.ledger_id.isnot(None), model.is_deleted == False)}      # noqa: E712
    balances = ledger_balances(as_on)
    parties, totals = [], dict.fromkeys(("net",) + BUCKETS, 0)
    for ledger in Ledger.query.order_by(Ledger.name).all():
        if ledger.id not in linked and party_kind(ledger.group) != wanted:
            continue
        rows, balance = ledger_bills(ledger, as_on, balances)
        if not rows:
            continue
        party = dict(dict.fromkeys(BUCKETS, 0), ledger=ledger, rows=rows, net=sign * balance)
        for r in rows:
            if r["is_bill"]:                # ageing sirf bill / invoice ka; advance aur On Account sirf net me
                party[bucket_of(r["late"])] += sign * r["pending"]
        for key in totals:
            totals[key] += party[key]
        parties.append(party)
    return parties, totals


# ---------------- Voucher ke item (Sales / Purchase / Credit / Debit note) ----------------

def voucher_items(voucher):
    """Auto voucher ke peeche ka document: item-wise lines Tally ke 'Accounting Invoice' jaisi. Return None agar document nahi (ya item nahi).
    Dict: title, doc_no, party, columns (header list), rows (list of list), notes (list of (label, amount)), doc_url."""
    from flask import url_for
    from app.models import PurchaseInvoice, PurchaseReturn, SalesInvoice, SalesReturn
    src, sid = voucher.source_type, voucher.source_id
    if not sid:
        return None
    pct = lambda v: ("%g%%" % v) if v else ""
    if src == "sales_invoice":
        doc = db.session.get(SalesInvoice, sid)
        if doc is None:
            return None
        rows = [[ln.product.name, "%g" % ln.qty, "%.2f" % ln.rate, pct(ln.discount_percent), pct(ln.tax_rate.rate_percent if ln.tax_rate else 0), "%.2f" % ln.net_value] for ln in doc.lines]
        notes = [(c.charge.name, -c.amount if c.effect == "minus" else c.amount) for c in doc.charge_lines]
        notes += [("Tax", doc.tax_total)]
        return {"title": "Sales invoice", "doc_no": doc.invoice_no, "party": doc.quotation.customer.name, "rows": rows, "notes": notes,
                "columns": ["Item", "Qty", "Rate", "Disc", "GST", "Amount"], "doc_url": url_for("sales_invoices.invoices_print", invoice_id=doc.id), "total": doc.total_amount}
    if src == "sales_return":
        doc = db.session.get(SalesReturn, sid)
        if doc is None:
            return None
        rows = [[ln.invoice_line.product.name, "%g" % ln.qty, "%.2f" % ln.invoice_line.rate, pct(ln.invoice_line.discount_percent),
                 pct(ln.invoice_line.tax_rate.rate_percent if ln.invoice_line.tax_rate else 0),
                 "%.2f" % round(ln.qty * ln.invoice_line.net_unit_price, 2)] for ln in doc.lines]
        return {"title": "Credit note", "doc_no": doc.return_no, "party": doc.invoice.quotation.customer.name, "rows": rows, "notes": [("Tax", doc.tax_total)],
                "columns": ["Item", "Qty", "Rate", "Disc", "GST", "Amount"], "doc_url": url_for("sales_returns.returns_print", return_id=doc.id), "total": doc.total_amount,
                "reason": doc.reason}
    if src == "purchase_invoice":
        doc = db.session.get(PurchaseInvoice, sid)
        if doc is None:
            return None
        rows = [[ln.raw_material.name, "%g %s" % (ln.qty, ln.unit.name if ln.unit else ""), "%.2f" % ln.rate, pct(ln.discount_percent), pct(ln.tax_percent), "%.2f" % ln.taxable_amount] for ln in doc.lines]
        return {"title": "Purchase bill", "doc_no": doc.pi_no, "party": doc.vendor.name, "ref": doc.vendor_invoice_no, "rows": rows,
                "notes": [("Charges", doc.charges_total), ("Tax", doc.tax_total)], "columns": ["Item", "Qty", "Rate", "Disc", "GST", "Amount"],
                "doc_url": None, "total": doc.total_amount}
    if src == "purchase_return":
        doc = db.session.get(PurchaseReturn, sid)
        if doc is None:
            return None
        rows = [[ln.invoice_line.raw_material.name, "%g" % ln.qty, "%.2f" % ln.invoice_line.rate, pct(ln.invoice_line.discount_percent), pct(ln.invoice_line.tax_percent),
                 "%.2f" % round(ln.qty * ln.invoice_line.rate * (1 - ln.invoice_line.discount_percent / 100), 2)] for ln in doc.lines]
        return {"title": "Debit note", "doc_no": doc.pr_no, "party": doc.invoice.vendor.name, "rows": rows, "notes": [("Charges", doc.charges_total), ("Tax", doc.tax_total)],
                "columns": ["Item", "Qty", "Rate", "Disc", "GST", "Amount"], "doc_url": None, "total": doc.total_amount,
                "reason": doc.reason}
    return None