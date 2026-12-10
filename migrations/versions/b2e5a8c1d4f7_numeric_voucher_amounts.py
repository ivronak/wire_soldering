"""voucher_entries.amount aur ledgers.opening_balance: Float -> Numeric(14,2) (Accounts T1e)

Revision ID: b2e5a8c1d4f7
Revises: a1d4f7c2b9e3
Create Date: 2026-12-09

Pehle amounts ko paise tak round karte hain (float ka chhota farak hata ke), phir column type Numeric(14,2). SQLite me data wahi rehta hai,
PostgreSQL par ye asli exact decimal ban jaata hai.
"""
import sqlalchemy as sa
from alembic import op

revision = "b2e5a8c1d4f7"
down_revision = "a1d4f7c2b9e3"
branch_labels = None
depends_on = None


def _is_numeric(bind, table, column):
    for col in sa.inspect(bind).get_columns(table):
        if col["name"] == column:
            return isinstance(col["type"], sa.Numeric) and not isinstance(col["type"], sa.Float)
    return False


def upgrade():
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE voucher_entries SET amount = ROUND(amount, 2)"))
    bind.execute(sa.text("UPDATE ledgers SET opening_balance = ROUND(opening_balance, 2)"))
    if not _is_numeric(bind, "voucher_entries", "amount"):
        with op.batch_alter_table("voucher_entries") as batch:
            batch.alter_column("amount", existing_type=sa.Float(), type_=sa.Numeric(14, 2), existing_nullable=False)
    if not _is_numeric(bind, "ledgers", "opening_balance"):
        with op.batch_alter_table("ledgers") as batch:
            batch.alter_column("opening_balance", existing_type=sa.Float(), type_=sa.Numeric(14, 2), existing_nullable=False)


def downgrade():
    with op.batch_alter_table("voucher_entries") as batch:
        batch.alter_column("amount", existing_type=sa.Numeric(14, 2), type_=sa.Float(), existing_nullable=False)
    with op.batch_alter_table("ledgers") as batch:
        batch.alter_column("opening_balance", existing_type=sa.Numeric(14, 2), type_=sa.Float(), existing_nullable=False)
