"""bill-wise ref type, name and due date

Revision ID: b3e8c1d5a9f2
Revises: a7d2f9c4b1e8
"""
from alembic import op
import sqlalchemy as sa

revision = "b3e8c1d5a9f2"
down_revision = "a7d2f9c4b1e8"
branch_labels = None
depends_on = None


def upgrade():
    # Purane saare refs invoice / bill ke saamne hi the, isliye default "Agst Ref"
    with op.batch_alter_table("voucher_bill_refs") as batch:
        batch.add_column(sa.Column("ref_type", sa.String(length=10), nullable=False, server_default="Agst Ref"))
        batch.add_column(sa.Column("ref_name", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("due_date", sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table("voucher_bill_refs") as batch:
        batch.drop_column("due_date")
        batch.drop_column("ref_name")
        batch.drop_column("ref_type")
