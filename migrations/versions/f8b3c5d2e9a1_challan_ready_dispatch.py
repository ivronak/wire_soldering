"""challan Ready -> Dispatched: dispatched_at / dispatched_by (Point 10, invoice pehle)

Revision ID: f8b3c5d2e9a1
Revises: e7a2b9c4d1f8
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "f8b3c5d2e9a1"
down_revision = "e7a2b9c4d1f8"
branch_labels = None
depends_on = None


def upgrade():
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("delivery_challans")}
    with op.batch_alter_table("delivery_challans") as batch:
        if "dispatched_at" not in existing:
            batch.add_column(sa.Column("dispatched_at", sa.DateTime(), nullable=True))
        if "dispatched_by_id" not in existing:
            batch.add_column(sa.Column("dispatched_by_id", sa.Integer(), nullable=True))
            batch.create_foreign_key("fk_challans_dispatched_by", "users", ["dispatched_by_id"], ["id"])
    # Purane challan banate hi Dispatched the (stock nikal chuka); unka koi badlav nahi. Naye challan "Ready" se shuru honge.


def downgrade():
    with op.batch_alter_table("delivery_challans") as batch:
        batch.drop_constraint("fk_challans_dispatched_by", type_="foreignkey")
        batch.drop_column("dispatched_by_id")
        batch.drop_column("dispatched_at")
