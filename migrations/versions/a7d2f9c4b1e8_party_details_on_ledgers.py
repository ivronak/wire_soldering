"""Tally se vendor / customer: ledger par party detail, group ka soft delete, Branch / Divisions group

Revision ID: a7d2f9c4b1e8
Revises: f5c9d3b8a2e6
Create Date: 2026-12-11

Sirf naye khaane jodta hai, purana koi data nahi badalta.
"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = "a7d2f9c4b1e8"
down_revision = "f5c9d3b8a2e6"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("chart_of_accounts_groups") as batch:
        batch.add_column(sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table("ledgers") as batch:
        batch.add_column(sa.Column("mailing_name", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("country", sa.String(length=60), nullable=True))
        batch.add_column(sa.Column("pincode", sa.String(length=10), nullable=True))
        batch.add_column(sa.Column("phone", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("gst_reg_type", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("place_of_supply", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("bill_by_bill", sa.Boolean(), server_default=sa.true(), nullable=False))
        batch.add_column(sa.Column("credit_days", sa.Integer(), nullable=True))

    # Tally ke standard groups me se "Branch / Divisions" hamare yahan nahi tha
    bind = op.get_bind()
    found = bind.execute(sa.text("SELECT id FROM chart_of_accounts_groups WHERE lower(name) = 'branch / divisions'")).first()
    if found is None:
        groups = sa.table("chart_of_accounts_groups", sa.column("name", sa.String), sa.column("classification", sa.String),
                          sa.column("is_system", sa.Boolean), sa.column("created_at", sa.DateTime))
        values = {"name": "Branch / Divisions", "classification": "LIABILITY", "is_system": True}
        if "created_at" in [c["name"] for c in sa.inspect(bind).get_columns("chart_of_accounts_groups")]:
            values["created_at"] = datetime.utcnow()
        op.bulk_insert(groups, [values])


def downgrade():
    with op.batch_alter_table("ledgers") as batch:
        for name in ("credit_days", "bill_by_bill", "place_of_supply", "gst_reg_type", "phone", "pincode", "country", "mailing_name"):
            batch.drop_column(name)
    with op.batch_alter_table("chart_of_accounts_groups") as batch:
        batch.drop_column("is_deleted")
