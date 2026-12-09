"""dispatch boxes: challan boxes_used + Packing stage band (Point 4)

Revision ID: d6f1a3b8c2e4
Revises: c5e8f2a9d1b7
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "d6f1a3b8c2e4"
down_revision = "c5e8f2a9d1b7"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("delivery_challans")}
    if "boxes_used" not in columns:
        with op.batch_alter_table("delivery_challans") as batch:
            batch.add_column(sa.Column("boxes_used", sa.Integer(), nullable=True))
    # Client meeting 3, Point 4: Packing stage Production se hata do (packing Dispatch par hoti hai). Sirf "Packing" naam wala stage inactive hota hai;
    # purane chalte orders ke stage rows waise hi rehte hain (wo order ki apni copy hai). Dobara chalane par kuch nahi badalta.
    bind.execute(sa.text("UPDATE work_stage SET is_active = 0 WHERE lower(trim(name)) = 'packing' AND is_deleted = 0 AND is_active = 1"))


def downgrade():
    with op.batch_alter_table("delivery_challans") as batch:
        batch.drop_column("boxes_used")
