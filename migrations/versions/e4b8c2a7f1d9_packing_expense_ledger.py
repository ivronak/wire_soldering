"""Packing Material Expense system ledger

Revision ID: e4b8c2a7f1d9
Revises: 7b3d9e1f4a62
Create Date: 2026-12-10

Sirf ek system ledger ADD: "Packing Material Expense" (Direct Expenses me). Dispatch me jo box lagte hain unka kharcha isme jaata hai.
Pehle se ho to kuch nahi karta.
"""
import sqlalchemy as sa
from alembic import op

revision = "e4b8c2a7f1d9"
down_revision = "7b3d9e1f4a62"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    groups = sa.table("chart_of_accounts_groups", sa.column("id", sa.Integer), sa.column("name", sa.String))
    ledgers = sa.table("ledgers", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("group_id", sa.Integer),
                       sa.column("opening_balance", sa.Numeric), sa.column("opening_balance_type", sa.String), sa.column("system_key", sa.String),
                       sa.column("is_system", sa.Boolean), sa.column("is_active", sa.Boolean), sa.column("created_at", sa.DateTime))
    if conn.execute(sa.select(ledgers.c.id).where(ledgers.c.system_key == "packing_expense")).first():
        return
    group_id = conn.execute(sa.select(groups.c.id).where(groups.c.name == "Direct Expenses")).scalar()
    conn.execute(ledgers.insert().values(name="Packing Material Expense", group_id=group_id, opening_balance=0, opening_balance_type="Dr",
                                         system_key="packing_expense", is_system=True, is_active=True, created_at=sa.func.current_timestamp()))


def downgrade():
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM ledgers WHERE system_key = 'packing_expense' AND id NOT IN (SELECT ledger_id FROM voucher_entries)"))
