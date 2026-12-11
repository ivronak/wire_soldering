"""dispatch and party details on sales invoices

Revision ID: c5a1d7e9f3b4
Revises: b3e8c1d5a9f2
"""
from alembic import op
import sqlalchemy as sa

revision = "c5a1d7e9f3b4"
down_revision = "b3e8c1d5a9f2"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("sales_invoices") as batch:
        batch.add_column(sa.Column("dispatch_details", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("party_details", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("sales_invoices") as batch:
        batch.drop_column("party_details")
        batch.drop_column("dispatch_details")
