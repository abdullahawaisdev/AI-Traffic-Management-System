"""camera preset calibration + speed limit

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
Create Date: 2026-12-04 16:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e4f5a6b7c8d9'
down_revision: Union[str, None] = 'd3e4f5a6b7c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('camera_presets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('calibration_json', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('speed_limit_kmh', sa.Integer(), nullable=False, server_default='80'))


def downgrade() -> None:
    with op.batch_alter_table('camera_presets', schema=None) as batch_op:
        batch_op.drop_column('speed_limit_kmh')
        batch_op.drop_column('calibration_json')