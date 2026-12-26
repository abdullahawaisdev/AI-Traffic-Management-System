"""challans + challan settings

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-12-04 17:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f5a6b7c8d9e0'
down_revision: Union[str, None] = 'e4f5a6b7c8d9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'challan_settings',
        sa.Column('speed_limit_kmh', sa.Integer(), nullable=False),
        sa.Column('fines_json', sa.JSON(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'challans',
        sa.Column('challan_no', sa.String(length=30), nullable=False),
        sa.Column('detection_id', sa.Integer(), nullable=True),
        sa.Column('track_id', sa.Integer(), nullable=True),
        sa.Column('vehicle_class', sa.String(length=30), nullable=True),
        sa.Column('plate', sa.String(length=20), nullable=True),
        sa.Column('vehicle_image', sa.String(length=500), nullable=True),
        sa.Column('plate_image', sa.String(length=500), nullable=True),
        sa.Column('evidence_image', sa.String(length=500), nullable=True),
        sa.Column('violation_type', sa.String(length=40), nullable=False),
        sa.Column('detected_speed', sa.Float(), nullable=True),
        sa.Column('speed_limit', sa.Integer(), nullable=True),
        sa.Column('fine_amount', sa.Integer(), nullable=False),
        sa.Column('location', sa.String(length=200), nullable=True),
        sa.Column('source_file', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('issued_at', sa.DateTime(), nullable=True),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['detection_id'], ['vehicle_detections.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('challans', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_challans_challan_no'), ['challan_no'], unique=True)


def downgrade() -> None:
    op.drop_table('challans')
    op.drop_table('challan_settings')