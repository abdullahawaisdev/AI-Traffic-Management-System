"""signal control tables

Revision ID: b1c2d3e4f5a6
Revises: ea4969c39293
Create Date: 2026-12-03 11:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b1c2d3e4f5a6'
down_revision: Union[str, None] = 'ea4969c39293'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'signal_settings',
        sa.Column('intersection_id', sa.Integer(), nullable=False),
        sa.Column('number_of_phases', sa.Integer(), nullable=False),
        sa.Column('lost_time_per_phase', sa.Float(), nullable=False),
        sa.Column('min_green', sa.Integer(), nullable=False),
        sa.Column('max_green', sa.Integer(), nullable=False),
        sa.Column('min_cycle', sa.Integer(), nullable=False),
        sa.Column('max_cycle', sa.Integer(), nullable=False),
        sa.Column('pedestrian_crossing_time', sa.Integer(), nullable=False),
        sa.Column('lanes_per_approach', sa.JSON(), nullable=True),
        sa.Column('saturation_flow', sa.Float(), nullable=False),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['intersection_id'], ['intersections.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('signal_settings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_signal_settings_intersection'), ['intersection_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_signal_settings_created_at'), ['created_at'], unique=False)

    op.create_table(
        'signal_plans',
        sa.Column('intersection_id', sa.Integer(), nullable=False),
        sa.Column('cycle_length', sa.Integer(), nullable=False),
        sa.Column('mode', sa.String(length=30), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('source', sa.String(length=30), nullable=False),
        sa.Column('oversaturated', sa.Boolean(), nullable=False),
        sa.Column('improvement_percent', sa.Float(), nullable=False),
        sa.Column('fixed_delay', sa.Float(), nullable=False),
        sa.Column('recommended_delay', sa.Float(), nullable=False),
        sa.Column('inputs_json', sa.JSON(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['intersection_id'], ['intersections.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('signal_plans', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_signal_plans_intersection'), ['intersection_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_signal_plans_created_at'), ['created_at'], unique=False)

    op.create_table(
        'signal_plan_phases',
        sa.Column('plan_id', sa.Integer(), nullable=False),
        sa.Column('phase_no', sa.Integer(), nullable=False),
        sa.Column('approach', sa.String(length=120), nullable=False),
        sa.Column('green', sa.Integer(), nullable=False),
        sa.Column('yellow', sa.Integer(), nullable=False),
        sa.Column('all_red', sa.Integer(), nullable=False),
        sa.Column('min_green', sa.Integer(), nullable=False),
        sa.Column('max_green', sa.Integer(), nullable=False),
        sa.Column('current_green', sa.Integer(), nullable=False),
        sa.Column('delta_green', sa.Integer(), nullable=False),
        sa.Column('flow_pcu_h', sa.Float(), nullable=False),
        sa.Column('y', sa.Float(), nullable=False),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['plan_id'], ['signal_plans.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('signal_plan_phases', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_signal_plan_phases_plan_id'), ['plan_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_signal_plan_phases_created_at'), ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('signal_plan_phases')
    op.drop_table('signal_plans')
    op.drop_table('signal_settings')