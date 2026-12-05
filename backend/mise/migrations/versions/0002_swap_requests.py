"""swap requests

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05 01:22:11.719153
"""

from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('swap_requests',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('schedule_id', sa.Integer(), nullable=False),
    sa.Column('from_staff_id', sa.String(length=32), nullable=False),
    sa.Column('to_staff_id', sa.String(length=32), nullable=True),
    sa.Column('day', sa.Integer(), nullable=False),
    sa.Column('start', sa.Integer(), nullable=False),
    sa.Column('end', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['from_staff_id'], ['staff.id'], ),
    sa.ForeignKeyConstraint(['schedule_id'], ['schedules.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['to_staff_id'], ['staff.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('swap_requests', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_swap_requests_from_staff_id'), ['from_staff_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_swap_requests_schedule_id'), ['schedule_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_swap_requests_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_swap_requests_to_staff_id'), ['to_staff_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('swap_requests', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_swap_requests_to_staff_id'))
        batch_op.drop_index(batch_op.f('ix_swap_requests_status'))
        batch_op.drop_index(batch_op.f('ix_swap_requests_schedule_id'))
        batch_op.drop_index(batch_op.f('ix_swap_requests_from_staff_id'))

    op.drop_table('swap_requests')
