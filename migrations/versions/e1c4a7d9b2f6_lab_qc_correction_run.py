"""lab qc correction run (start / complete time of a Need correction)

Revision ID: e1c4a7d9b2f6
Revises: 0c3bd470caac
Create Date: 2026-12-08 15:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e1c4a7d9b2f6'
down_revision = '0c3bd470caac'
branch_labels = None
depends_on = None


def upgrade():
    # Point 1 (client meeting 3): "Need correction" ka extra time — Start correction / Complete correction ka time aur kisne dabaya.
    # Sab naye columns nullable hain: purani rows me khaali rehte hain.
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns('stage_lab_qc')}
    with op.batch_alter_table('stage_lab_qc', schema=None) as batch_op:
        if 'corr_started_at' not in existing:
            batch_op.add_column(sa.Column('corr_started_at', sa.DateTime(), nullable=True))
        if 'corr_started_by_id' not in existing:
            batch_op.add_column(sa.Column('corr_started_by_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key('fk_stage_lab_qc_corr_started_by', 'users', ['corr_started_by_id'], ['id'])
        if 'corr_completed_at' not in existing:
            batch_op.add_column(sa.Column('corr_completed_at', sa.DateTime(), nullable=True))
        if 'corr_completed_by_id' not in existing:
            batch_op.add_column(sa.Column('corr_completed_by_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key('fk_stage_lab_qc_corr_completed_by', 'users', ['corr_completed_by_id'], ['id'])


def downgrade():
    with op.batch_alter_table('stage_lab_qc', schema=None) as batch_op:
        batch_op.drop_constraint('fk_stage_lab_qc_corr_completed_by', type_='foreignkey')
        batch_op.drop_constraint('fk_stage_lab_qc_corr_started_by', type_='foreignkey')
        batch_op.drop_column('corr_completed_by_id')
        batch_op.drop_column('corr_completed_at')
        batch_op.drop_column('corr_started_by_id')
        batch_op.drop_column('corr_started_at')
