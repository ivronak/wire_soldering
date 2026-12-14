"""uploaded gstr-2b files

Revision ID: a9c3e5f7b2d4
Revises: f6a2d8c4b1e9
Create Date: 2026-12-14

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a9c3e5f7b2d4'
down_revision = 'f6a2d8c4b1e9'
branch_labels = None
depends_on = None


def upgrade():
    # 4.2: nayi table, purane data me kuch nahi badalta
    op.create_table('gstr2b_files',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('period', sa.Date(), nullable=False),
        sa.Column('file_name', sa.String(length=120), nullable=False),
        sa.Column('docs', sa.JSON(), nullable=False),
        sa.Column('other_count', sa.Integer(), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer(), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['uploaded_by_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_gstr2b_files_period', 'gstr2b_files', ['period'])


def downgrade():
    op.drop_index('ix_gstr2b_files_period', table_name='gstr2b_files')
    op.drop_table('gstr2b_files')
