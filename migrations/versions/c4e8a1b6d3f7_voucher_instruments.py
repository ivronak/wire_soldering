"""cheque number and date on vouchers (cheque register)

Revision ID: c4e8a1b6d3f7
Revises: b1d7f3a9c5e2
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c4e8a1b6d3f7'
down_revision = 'b1d7f3a9c5e2'
branch_labels = None
depends_on = None


def upgrade():
    # 7.6: nayi khaali table, purane voucher me kuch nahi badalta
    op.create_table(
        'voucher_instruments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('voucher_id', sa.Integer(), nullable=False),
        sa.Column('ledger_id', sa.Integer(), nullable=False),
        sa.Column('instrument_no', sa.String(length=20), nullable=False),
        sa.Column('instrument_date', sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(['ledger_id'], ['ledgers.id']),
        sa.ForeignKeyConstraint(['voucher_id'], ['vouchers.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('voucher_id'),
    )
    with op.batch_alter_table('voucher_instruments') as batch_op:
        batch_op.create_index('ix_voucher_instruments_ledger_id', ['ledger_id'], unique=False)


def downgrade():
    op.drop_table('voucher_instruments')
