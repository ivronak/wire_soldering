"""voucher bill refs (Tally bill-wise details: Receipt / Payment voucher ka paisa invoice / bill ke saamne)

Revision ID: 5609f0b9da30
Revises: c3f6b9d2e5a8
Create Date: 2026-12-09 16:33:43.192731

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5609f0b9da30'
down_revision = 'c3f6b9d2e5a8'
branch_labels = None
depends_on = None


def upgrade():
    # Sirf nayi table. (Autogenerate ne 'uq_vouchers_type_fy_seq' girane ko bhi bola tha — wo index voucher numbering ki uniqueness hai, hataya nahi.)
    op.create_table('voucher_bill_refs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('voucher_id', sa.Integer(), nullable=False),
    sa.Column('ledger_id', sa.Integer(), nullable=False),
    sa.Column('sales_invoice_id', sa.Integer(), nullable=True),
    sa.Column('purchase_invoice_id', sa.Integer(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2, asdecimal=False), nullable=False),
    sa.ForeignKeyConstraint(['ledger_id'], ['ledgers.id'], name=op.f('fk_voucher_bill_refs_ledger_id_ledgers')),
    sa.ForeignKeyConstraint(['purchase_invoice_id'], ['purchase_invoices.id'], name=op.f('fk_voucher_bill_refs_purchase_invoice_id_purchase_invoices')),
    sa.ForeignKeyConstraint(['sales_invoice_id'], ['sales_invoices.id'], name=op.f('fk_voucher_bill_refs_sales_invoice_id_sales_invoices')),
    sa.ForeignKeyConstraint(['voucher_id'], ['vouchers.id'], name=op.f('fk_voucher_bill_refs_voucher_id_vouchers')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_voucher_bill_refs'))
    )
    with op.batch_alter_table('voucher_bill_refs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_voucher_bill_refs_purchase_invoice_id'), ['purchase_invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_voucher_bill_refs_sales_invoice_id'), ['sales_invoice_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_voucher_bill_refs_voucher_id'), ['voucher_id'], unique=False)


def downgrade():
    with op.batch_alter_table('voucher_bill_refs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_voucher_bill_refs_voucher_id'))
        batch_op.drop_index(batch_op.f('ix_voucher_bill_refs_sales_invoice_id'))
        batch_op.drop_index(batch_op.f('ix_voucher_bill_refs_purchase_invoice_id'))

    op.drop_table('voucher_bill_refs')
