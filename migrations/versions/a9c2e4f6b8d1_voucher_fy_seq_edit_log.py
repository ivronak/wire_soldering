"""voucher: financial year + per-type sequence, voucher edit log (Accounts T1a/T1b)

Revision ID: a9c2e4f6b8d1
Revises: f8b3c5d2e9a1
Create Date: 2026-12-09
"""
import sqlalchemy as sa
from alembic import op

revision = "a9c2e4f6b8d1"
down_revision = "f8b3c5d2e9a1"
branch_labels = None
depends_on = None

FY_START_MONTH = 4


def _label(d):
    start = d.year if d.month >= FY_START_MONTH else d.year - 1
    return "%d-%02d" % (start, (start + 1) % 100)


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("vouchers")}
    # Idempotent: pehle se column ho to dobara nahi banate
    if "fy" not in cols:
        op.add_column("vouchers", sa.Column("fy", sa.String(7), nullable=True))
        op.create_index("ix_vouchers_fy", "vouchers", ["fy"])
    if "seq" not in cols:
        op.add_column("vouchers", sa.Column("seq", sa.Integer(), nullable=True))

    # Purane vouchers ka backfill: date se FY, phir (type, FY) me id ke order se 1, 2, 3...
    rows = bind.execute(sa.text("SELECT id, voucher_type, voucher_date FROM vouchers ORDER BY voucher_date, id")).fetchall()
    counters = {}
    for vid, vtype, vdate in rows:
        if isinstance(vdate, str):
            from datetime import date
            vdate = date.fromisoformat(vdate[:10])
        label = _label(vdate)
        key = (vtype, label)
        counters[key] = counters.get(key, 0) + 1
        bind.execute(sa.text("UPDATE vouchers SET fy = :fy, seq = :seq WHERE id = :id"), {"fy": label, "seq": counters[key], "id": vid})

    existing = {i["name"] for i in sa.inspect(bind).get_indexes("vouchers")}
    if "uq_vouchers_type_fy_seq" not in existing:
        op.create_index("uq_vouchers_type_fy_seq", "vouchers", ["voucher_type", "fy", "seq"], unique=True)

    if "voucher_edit_log" not in insp.get_table_names():
        op.create_table(
            "voucher_edit_log",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("voucher_id", sa.Integer(), sa.ForeignKey("vouchers.id"), nullable=False),
            sa.Column("action", sa.String(12), nullable=False),
            sa.Column("at", sa.DateTime(), nullable=False),
            sa.Column("by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("note", sa.String(255), nullable=True),
            sa.Column("before_json", sa.Text(), nullable=True),
        )
        op.create_index("ix_voucher_edit_log_voucher_id", "voucher_edit_log", ["voucher_id"])
        # Purane har voucher ke liye "Created" ki ek entry (audit trail shuru se dikhe)
        bind.execute(sa.text(
            "INSERT INTO voucher_edit_log (voucher_id, action, at, by_id, note) "
            "SELECT id, 'Created', COALESCE(created_at, CURRENT_TIMESTAMP), created_by_id, 'Created (before edit log existed)' FROM vouchers"))


def downgrade():
    op.drop_index("ix_voucher_edit_log_voucher_id", table_name="voucher_edit_log")
    op.drop_table("voucher_edit_log")
    op.drop_index("uq_vouchers_type_fy_seq", table_name="vouchers")
    op.drop_index("ix_vouchers_fy", table_name="vouchers")
    with op.batch_alter_table("vouchers") as batch:
        batch.drop_column("seq")
        batch.drop_column("fy")
