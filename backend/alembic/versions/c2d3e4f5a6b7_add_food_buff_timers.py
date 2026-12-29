"""add food buff timers

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-12-29 22:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c2d3e4f5a6b7'
down_revision: Union[str, Sequence[str], None] = 'b1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('players', sa.Column('food_buff_stat', sa.String(length=16), nullable=True))
    op.add_column('players', sa.Column('food_buff_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('players', sa.Column('food_cooldown_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('players', 'food_cooldown_until')
    op.drop_column('players', 'food_buff_until')
    op.drop_column('players', 'food_buff_stat')
