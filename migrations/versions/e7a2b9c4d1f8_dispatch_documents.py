"""dispatch all-in-one documents: challan lr_no / eway_no / doc_plan, invoice irn (Point 10)

Revision ID: e7a2b9c4d1f8
Revises: d6f1a3b8c2e4
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "e7a2b9c4d1f8"
down_revision = "d6f1a3b8c2e4"
branch_labels = None
depends_on = None


def _missing(table, names):
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    return [n for n in names if n not in existing]


def upgrade():
    todo = _missing("delivery_challans", ["lr_no", "eway_no", "doc_plan"])
    if todo:
        with op.batch_alter_table("delivery_challans") as batch:
            if "lr_no" in todo:
                batch.add_column(sa.Column("lr_no", sa.String(length=40), nullable=True))
            if "eway_no" in todo:
                batch.add_column(sa.Column("eway_no", sa.String(length=20), nullable=True))
            if "doc_plan" in todo:
                batch.add_column(sa.Column("doc_plan", sa.JSON(), nullable=True))
    if _missing("sales_invoices", ["irn"]):
        with op.batch_alter_table("sales_invoices") as batch:
            batch.add_column(sa.Column("irn", sa.String(length=64), nullable=True))


def downgrade():
    with op.batch_alter_table("sales_invoices") as batch:
        batch.drop_column("irn")
    with op.batch_alter_table("delivery_challans") as batch:
        batch.drop_column("doc_plan")
        batch.drop_column("eway_no")
        batch.drop_column("lr_no")
