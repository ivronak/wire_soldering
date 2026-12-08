"""unit allow_decimal (Unit master setting: whole numbers vs decimal)

Revision ID: a3c9e5d1f7b2
Revises: f2d8b4c6a9e1
Create Date: 2026-12-08 16:32:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a3c9e5d1f7b2'
down_revision = 'f2d8b4c6a9e1'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns('units')}
    if 'allow_decimal' not in cols:
        with op.batch_alter_table('units', schema=None) as batch_op:
            batch_op.add_column(sa.Column('allow_decimal', sa.Boolean(), server_default='1', nullable=False))
        # Seed existing count units as whole-number-only (user can change anytime in Masters -> Units)
        bind.execute(sa.text(
            "UPDATE units SET allow_decimal = 0 WHERE UPPER(code) IN ('PCS', 'PC', 'BOX', 'ROLL', 'SET', 'NOS', 'PKT', 'BAG', 'UNIT')"
        ))


def downgrade():
    with op.batch_alter_table('units', schema=None) as batch_op:
        batch_op.drop_column('allow_decimal')
