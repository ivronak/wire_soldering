"""hsn code wise gst rates

Revision ID: f6a2d8c4b1e9
Revises: e4b7c1a9d2f3
Create Date: 2026-12-14

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f6a2d8c4b1e9'
down_revision = 'e4b7c1a9d2f3'
branch_labels = None
depends_on = None


def upgrade():
    # 3.7: nayi table, purane data me kuch nahi badalta
    op.create_table('hsn_rates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('hsn_code', sa.String(length=8), nullable=False),
        sa.Column('description', sa.String(length=100), nullable=True),
        sa.Column('tax_rate_id', sa.Integer(), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['tax_rate_id'], ['tax_rates.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_hsn_rates_hsn_code', 'hsn_rates', ['hsn_code'])


def downgrade():
    op.drop_index('ix_hsn_rates_hsn_code', table_name='hsn_rates')
    op.drop_table('hsn_rates')
