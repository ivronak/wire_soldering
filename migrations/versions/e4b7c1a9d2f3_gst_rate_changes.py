"""gst rate changes by date

Revision ID: e4b7c1a9d2f3
Revises: d2f8a4c6e1b7
Create Date: 2026-12-14

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e4b7c1a9d2f3'
down_revision = 'd2f8a4c6e1b7'
branch_labels = None
depends_on = None


def upgrade():
    # 3.6: nayi table, purane data me kuch nahi badalta
    op.create_table('gst_rate_changes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('applicable_from', sa.Date(), nullable=False),
        sa.Column('tax_rate_id', sa.Integer(), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['product_id'], ['products.id']),
        sa.ForeignKeyConstraint(['tax_rate_id'], ['tax_rates.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_gst_rate_changes_product_id', 'gst_rate_changes', ['product_id'])


def downgrade():
    op.drop_index('ix_gst_rate_changes_product_id', table_name='gst_rate_changes')
    op.drop_table('gst_rate_changes')
