"""signal recommendations table

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-12-04 15:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd3e4f5a6b7c8'
down_revision: Union[str, None] = 'c2d3e4f5a6b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'signal_recommendations',
        sa.Column('detection_id', sa.Integer(), nullable=True),
        sa.Column('intersection_id', sa.Integer(), nullable=True),
        sa.Column('scene_type', sa.String(length=20), nullable=False),
        sa.Column('mode', sa.String(length=30), nullable=False),
        sa.Column('cycle_length', sa.Integer(), nullable=False),
        sa.Column('y_sum', sa.Float(), nullable=False),
        sa.Column('oversaturated', sa.Boolean(), nullable=False),
        sa.Column('plan_json', sa.JSON(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['detection_id'], ['vehicle_detections.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['intersection_id'], ['intersections.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('signal_recommendations')