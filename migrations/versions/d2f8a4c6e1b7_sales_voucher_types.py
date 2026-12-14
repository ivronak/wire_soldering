"""sales voucher types

Revision ID: d2f8a4c6e1b7
Revises: c5a1d7e9f3b4
"""
from alembic import op
import sqlalchemy as sa

revision = "d2f8a4c6e1b7"
down_revision = "c5a1d7e9f3b4"
branch_labels = None
depends_on = None


def upgrade():
    table = op.create_table(
        "sales_voucher_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=50), nullable=False, unique=True),
        sa.Column("prefix", sa.String(length=6), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
    )
    # Client ke asli TallyPrime ke paanch Sales type. Ye sirf shuruaati data hai: Tally screen se badal / jod sakte hain.
    op.bulk_insert(table, [{"name": name, "prefix": None, "is_active": True} for name in ("Sales", "Bill Sales", "Cash Sales", "GST Sales", "Local Sales")])
    with op.batch_alter_table("sales_invoices") as batch:
        batch.add_column(sa.Column("sales_type_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_sales_invoices_sales_type_id", "sales_voucher_types", ["sales_type_id"], ["id"])


def downgrade():
    with op.batch_alter_table("sales_invoices") as batch:
        batch.drop_constraint("fk_sales_invoices_sales_type_id", type_="foreignkey")
        batch.drop_column("sales_type_id")
    op.drop_table("sales_voucher_types")
