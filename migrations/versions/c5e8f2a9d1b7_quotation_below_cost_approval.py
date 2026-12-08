"""quotation below-cost approval (loss_note, loss_approved_by, loss_approved_at)

Revision ID: c5e8f2a9d1b7
Revises: b4d7a1c8e3f5
Create Date: 2026-12-08 19:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c5e8f2a9d1b7'
down_revision = 'b4d7a1c8e3f5'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns('quotations')}
    with op.batch_alter_table('quotations', schema=None) as batch_op:
        if 'loss_note' not in cols:
            batch_op.add_column(sa.Column('loss_note', sa.String(length=255), nullable=True))
        if 'loss_approved_by_id' not in cols:
            batch_op.add_column(sa.Column('loss_approved_by_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key('fk_quotations_loss_approved_by', 'users', ['loss_approved_by_id'], ['id'])
        if 'loss_approved_at' not in cols:
            batch_op.add_column(sa.Column('loss_approved_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('quotations', schema=None) as batch_op:
        batch_op.drop_column('loss_approved_at')
        batch_op.drop_constraint('fk_quotations_loss_approved_by', type_='foreignkey')
        batch_op.drop_column('loss_approved_by_id')
        batch_op.drop_column('loss_note')
