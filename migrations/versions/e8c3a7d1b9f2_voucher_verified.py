"""voucher verified mark (who checked the entry and when)

Revision ID: e8c3a7d1b9f2
Revises: d7b2e9c4a5f1
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e8c3a7d1b9f2'
down_revision = 'd7b2e9c4a5f1'
branch_labels = None
depends_on = None


def upgrade():
    # 8.3: do khaali column; purane vouchers "unverified" rahenge. Table dobara nahi banti (batch nahi), sirf ALTER ADD COLUMN
    op.add_column('vouchers', sa.Column('verified_at', sa.DateTime(), nullable=True))
    op.add_column('vouchers', sa.Column('verified_by_id', sa.Integer(), nullable=True))
    if op.get_bind().dialect.name != 'sqlite':           # SQLite ALTER me constraint nahi jod sakta (aur wahan FK lagna zaroori bhi nahi); PostgreSQL par jod do
        op.create_foreign_key('fk_vouchers_verified_by_id_users', 'vouchers', 'users', ['verified_by_id'], ['id'])


def downgrade():
    with op.batch_alter_table('vouchers') as batch_op:
        batch_op.drop_column('verified_by_id')
        batch_op.drop_column('verified_at')
