"""return requests (Store return maangta hai, accountant Tally me Credit / Debit note banata hai)

Revision ID: 7b3d9e1f4a62
Revises: 5609f0b9da30
Create Date: 2026-12-10

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7b3d9e1f4a62'
down_revision = '5609f0b9da30'
branch_labels = None
depends_on = None


def upgrade():
    # Sirf do nayi tables — purani kisi table me badlav nahi
    op.create_table('return_requests',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('request_no', sa.String(length=20), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('sales_invoice_id', sa.Integer(), nullable=True),
    sa.Column('purchase_invoice_id', sa.Integer(), nullable=True),
    sa.Column('request_date', sa.Date(), nullable=False),
    sa.Column('reason', sa.String(length=255), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('sales_return_id', sa.Integer(), nullable=True),
    sa.Column('purchase_return_id', sa.Integer(), nullable=True),
    sa.Column('closed_note', sa.String(length=255), nullable=True),
    sa.Column('closed_at', sa.DateTime(), nullable=True),
    sa.Column('closed_by_id', sa.Integer(), nullable=True),
    sa.Column('created_by_id', sa.Integer(), nullable=True),
    sa.Column('is_deleted', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['sales_invoice_id'], ['sales_invoices.id'], name=op.f('fk_return_requests_sales_invoice_id_sales_invoices')),
    sa.ForeignKeyConstraint(['purchase_invoice_id'], ['purchase_invoices.id'], name=op.f('fk_return_requests_purchase_invoice_id_purchase_invoices')),
    sa.ForeignKeyConstraint(['sales_return_id'], ['sales_returns.id'], name=op.f('fk_return_requests_sales_return_id_sales_returns')),
    sa.ForeignKeyConstraint(['purchase_return_id'], ['purchase_returns.id'], name=op.f('fk_return_requests_purchase_return_id_purchase_returns')),
    sa.ForeignKeyConstraint(['closed_by_id'], ['users.id'], name=op.f('fk_return_requests_closed_by_id_users')),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_return_requests_created_by_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_return_requests')),
    sa.UniqueConstraint('request_no', name=op.f('uq_return_requests_request_no'))
    )
    op.create_table('return_request_lines',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.Integer(), nullable=False),
    sa.Column('sales_invoice_line_id', sa.Integer(), nullable=True),
    sa.Column('purchase_invoice_line_id', sa.Integer(), nullable=True),
    sa.Column('qty', sa.Float(), nullable=False),
    sa.Column('damaged_qty', sa.Float(), nullable=False),
    sa.Column('rejected_qty', sa.Float(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['request_id'], ['return_requests.id'], name=op.f('fk_return_request_lines_request_id_return_requests')),
    sa.ForeignKeyConstraint(['sales_invoice_line_id'], ['sales_invoice_lines.id'], name=op.f('fk_return_request_lines_sales_invoice_line_id_sales_invoice_lines')),
    sa.ForeignKeyConstraint(['purchase_invoice_line_id'], ['purchase_invoice_lines.id'], name=op.f('fk_return_request_lines_purchase_invoice_line_id_purchase_invoice_lines')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_return_request_lines'))
    )


def downgrade():
    op.drop_table('return_request_lines')
    op.drop_table('return_requests')
