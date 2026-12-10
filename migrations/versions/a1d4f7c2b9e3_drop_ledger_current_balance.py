"""ledgers.current_balance column hatao (balance ab sirf voucher entries se) — Accounts T1d

Revision ID: a1d4f7c2b9e3
Revises: a9c2e4f6b8d1
Create Date: 2026-12-09

Hatane se pehle har party ledger (Customer / Vendor) ka (purana current_balance - vouchers ka balance) FARAK ek Opening voucher me daalte hain,
taaki column hatne ke baad bhi har party ka balance bilkul wahi dikhe jo pehle dikhta tha. Farak 0 ho (jo aam taur par hota hai) to kuch nahi banta.
"""
from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "a1d4f7c2b9e3"
down_revision = "a9c2e4f6b8d1"
branch_labels = None
depends_on = None

FY_START_MONTH = 4


def _fy(d):
    start = d.year if d.month >= FY_START_MONTH else d.year - 1
    return "%d-%02d" % (start, (start + 1) % 100)


def _cents(x):
    return int(round(float(x or 0) * 100))


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("ledgers")}
    if "current_balance" not in cols:
        return                                          # pehle hi hat chuka (dobara chalane par safe)

    counter = bind.execute(sa.text("SELECT id FROM ledgers WHERE system_key = 'opening_balance'")).scalar()
    parties = bind.execute(sa.text(
        "SELECT l.id, l.name, l.current_balance FROM ledgers l JOIN chart_of_accounts_groups g ON g.id = l.group_id "
        "WHERE l.is_system = 0 AND l.system_key IS NULL AND g.name IN ('Sundry Debtors', 'Sundry Creditors') ORDER BY l.id")).fetchall()
    today = date.today()
    fy = _fy(today)
    for ledger_id, name, current in parties:
        rows = bind.execute(sa.text("SELECT side, amount FROM voucher_entries WHERE ledger_id = :i"), {"i": ledger_id}).fetchall()
        from_entries = sum(_cents(a) if s == "Cr" else -_cents(a) for s, a in rows)
        gap = _cents(current) - from_entries
        if gap == 0:
            continue
        if counter is None:
            raise RuntimeError("System ledger 'opening_balance' is missing, cannot carry the old balance of %s." % name)
        party_side, counter_side = ("Cr", "Dr") if gap > 0 else ("Dr", "Cr")
        amount = abs(gap) / 100
        seq = (bind.execute(sa.text("SELECT MAX(seq) FROM vouchers WHERE voucher_type = 'Opening' AND fy = :fy"), {"fy": fy}).scalar() or 0) + 1
        number = "OP/%s/%04d" % (fy[2:], seq)
        narration = "Opening balance carried from old balance column - %s" % name
        res = bind.execute(sa.text(
            "INSERT INTO vouchers (voucher_no, fy, seq, voucher_type, voucher_date, narration, source_type, source_id, status, created_at) "
            "VALUES (:no, :fy, :seq, 'Opening', :d, :n, 'ledger_opening', :src, 'Posted', CURRENT_TIMESTAMP)"),
            {"no": number, "fy": fy, "seq": seq, "d": today.isoformat(), "n": narration[:255], "src": ledger_id})
        vid = res.lastrowid
        for lid, side in ((ledger_id, party_side), (counter, counter_side)):
            bind.execute(sa.text("INSERT INTO voucher_entries (voucher_id, ledger_id, side, amount) VALUES (:v, :l, :s, :a)"),
                         {"v": vid, "l": lid, "s": side, "a": amount})
        bind.execute(sa.text("INSERT INTO voucher_edit_log (voucher_id, action, at, note) VALUES (:v, 'Created', CURRENT_TIMESTAMP, 'Created by migration (old balance carried)')"), {"v": vid})

    with op.batch_alter_table("ledgers") as batch:
        batch.drop_column("current_balance")


def downgrade():
    bind = op.get_bind()
    with op.batch_alter_table("ledgers") as batch:
        batch.add_column(sa.Column("current_balance", sa.Float(), nullable=False, server_default="0"))
    # Wapas bharo: voucher entries se (Cr plus / Dr minus)
    rows = bind.execute(sa.text("SELECT ledger_id, side, amount FROM voucher_entries")).fetchall()
    totals = {}
    for lid, side, amount in rows:
        totals[lid] = totals.get(lid, 0) + (_cents(amount) if side == "Cr" else -_cents(amount))
    for lid, cents in totals.items():
        bind.execute(sa.text("UPDATE ledgers SET current_balance = :b WHERE id = :i"), {"b": cents / 100, "i": lid})
