"""fixed cost categories (category master, period lines, month lines, app settings)

Revision ID: b4d7a1c8e3f5
Revises: a3c9e5d1f7b2
Create Date: 2026-12-08 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b4d7a1c8e3f5'
down_revision = 'a3c9e5d1f7b2'
branch_labels = None
depends_on = None

# Client ne jo 6 categories batayi thi (Admin baad me nayi jod / band kar sakta hai)
DEFAULT_CATEGORIES = ["Rent", "Salary", "Light Bill", "Office Misc", "Petrol / Diesel", "Extra / Breakdown"]


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if 'fixed_cost_categories' not in tables:
        op.create_table(
            'fixed_cost_categories',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=60), nullable=False),
            sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
            sa.Column('is_active', sa.Boolean(), server_default='1', nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('name'),
        )
        for index, name in enumerate(DEFAULT_CATEGORIES, start=1):
            bind.execute(sa.text("INSERT INTO fixed_cost_categories (name, sort_order, is_active) VALUES (:n, :s, 1)"), {"n": name, "s": index})

    if 'fixed_cost_period_lines' not in tables:
        op.create_table(
            'fixed_cost_period_lines',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('period_id', sa.Integer(), nullable=False),
            sa.Column('category_id', sa.Integer(), nullable=False),
            sa.Column('amount', sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(['period_id'], ['fixed_cost_periods.id']),
            sa.ForeignKeyConstraint(['category_id'], ['fixed_cost_categories.id']),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'fixed_cost_month_lines' not in tables:
        op.create_table(
            'fixed_cost_month_lines',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('month_id', sa.Integer(), nullable=False),
            sa.Column('category_id', sa.Integer(), nullable=False),
            sa.Column('amount', sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(['month_id'], ['fixed_cost_months.id']),
            sa.ForeignKeyConstraint(['category_id'], ['fixed_cost_categories.id']),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'app_settings' not in tables:
        op.create_table(
            'app_settings',
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('key', sa.String(length=60), nullable=False),
            sa.Column('value', sa.String(length=255), nullable=True),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('key'),
        )


def downgrade():
    op.drop_table('app_settings')
    op.drop_table('fixed_cost_month_lines')
    op.drop_table('fixed_cost_period_lines')
    op.drop_table('fixed_cost_categories')
