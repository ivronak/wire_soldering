"""e-invoice acknowledgement and signed qr on sales invoices

Revision ID: b1d7f3a9c5e2
Revises: a9c3e5f7b2d4
Create Date: 2026-12-15

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b1d7f3a9c5e2'
down_revision = 'a9c3e5f7b2d4'
branch_labels = None
depends_on = None


def upgrade():
    # 6.5: teen khaali column, purane bill me kuch nahi badalta
    op.add_column('sales_invoices', sa.Column('ack_no', sa.String(length=20), nullable=True))
    op.add_column('sales_invoices', sa.Column('ack_date', sa.Date(), nullable=True))
    op.add_column('sales_invoices', sa.Column('signed_qr', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('sales_invoices') as batch_op:
        batch_op.drop_column('signed_qr')
        batch_op.drop_column('ack_date')
        batch_op.drop_column('ack_no')
