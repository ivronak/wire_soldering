"""review stock (output review_qty + review_stock_items + review_stock_actions)

Revision ID: f2d8b4c6a9e1
Revises: e1c4a7d9b2f6
Create Date: 2026-12-08 15:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f2d8b4c6a9e1'
down_revision = 'e1c4a7d9b2f6'
branch_labels = None
depends_on = None


def upgrade():
    # Point 3 (client meeting 3): ProductionOutput par review_qty + alag ReviewStockItem & ReviewStockAction tables.
    bind = op.get_bind()
    insp = sa.inspect(bind)
    out_cols = {c["name"] for c in insp.get_columns('production_outputs')}
    if 'review_qty' not in out_cols:
        with op.batch_alter_table('production_outputs', schema=None) as batch_op:
            batch_op.add_column(sa.Column('review_qty', sa.Float(), server_default='0', nullable=False))

    tables = set(insp.get_table_names())
    if 'review_stock_items' not in tables:
        op.create_table(
            'review_stock_items',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('review_no', sa.String(length=24), nullable=False),
            sa.Column('production_output_id', sa.Integer(), nullable=False),
            sa.Column('production_order_id', sa.Integer(), nullable=False),
            sa.Column('product_id', sa.Integer(), nullable=False),
            sa.Column('fg_warehouse_id', sa.Integer(), nullable=True),
            sa.Column('qty', sa.Float(), nullable=False),
            sa.Column('remaining_qty', sa.Float(), nullable=False),
            sa.Column('unit_weight', sa.Float(), server_default='1', nullable=False),
            sa.Column('status', sa.String(length=15), server_default='Open', nullable=False),
            sa.Column('note', sa.String(length=255), nullable=True),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id']),
            sa.ForeignKeyConstraint(['fg_warehouse_id'], ['warehouses.id']),
            sa.ForeignKeyConstraint(['product_id'], ['products.id']),
            sa.ForeignKeyConstraint(['production_order_id'], ['production_orders.id']),
            sa.ForeignKeyConstraint(['production_output_id'], ['production_outputs.id']),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('review_no'),
        )
    if 'review_stock_actions' not in tables:
        op.create_table(
            'review_stock_actions',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('item_id', sa.Integer(), nullable=False),
            sa.Column('action_type', sa.String(length=15), nullable=False),
            sa.Column('qty', sa.Float(), nullable=False),
            sa.Column('kg', sa.Float(), nullable=False),
            sa.Column('target_product_id', sa.Integer(), nullable=True),
            sa.Column('target_qty', sa.Float(), nullable=True),
            sa.Column('target_batch_no', sa.String(length=40), nullable=True),
            sa.Column('note', sa.String(length=255), nullable=True),
            sa.Column('acted_by_id', sa.Integer(), nullable=True),
            sa.Column('acted_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['acted_by_id'], ['users.id']),
            sa.ForeignKeyConstraint(['item_id'], ['review_stock_items.id']),
            sa.ForeignKeyConstraint(['target_product_id'], ['products.id']),
            sa.PrimaryKeyConstraint('id'),
        )


def downgrade():
    op.drop_table('review_stock_actions')
    op.drop_table('review_stock_items')
    with op.batch_alter_table('production_outputs', schema=None) as batch_op:
        batch_op.drop_column('review_qty')
