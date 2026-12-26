"""vehicle detection phase1: camera presets + detection columns

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-12-04 14:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c2d3e4f5a6b7'
down_revision: Union[str, None] = 'b1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'camera_presets',
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('scene_type', sa.String(length=20), nullable=False),
        sa.Column('video_source', sa.String(length=20), nullable=False),
        sa.Column('intersection_id', sa.Integer(), nullable=True),
        sa.Column('road_name', sa.String(length=140), nullable=True),
        sa.Column('road_type', sa.String(length=40), nullable=False),
        sa.Column('zones_json', sa.JSON(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['intersection_id'], ['intersections.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('vehicle_detections', schema=None) as batch_op:
        batch_op.add_column(sa.Column('scene_type', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('video_source', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('reliability', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('accuracy_json', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('vehicle_detections', schema=None) as batch_op:
        batch_op.drop_column('accuracy_json')
        batch_op.drop_column('reliability')
        batch_op.drop_column('video_source')
        batch_op.drop_column('scene_type')
    op.drop_table('camera_presets')