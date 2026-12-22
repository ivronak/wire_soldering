"""last day of access for a user (CA login that stops on a date)

Revision ID: d7b2e9c4a5f1
Revises: c4e8a1b6d3f7
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd7b2e9c4a5f1'
down_revision = 'c4e8a1b6d3f7'
branch_labels = None
depends_on = None


def upgrade():
    # 8.1: ek khaali column, purane users par koi seema nahi
    op.add_column('users', sa.Column('access_until', sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('access_until')
