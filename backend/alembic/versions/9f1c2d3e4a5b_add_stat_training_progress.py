"""add stat training progress

Revision ID: 9f1c2d3e4a5b
Revises: e5cd7029e8c0
Create Date: 2026-12-26 20:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9f1c2d3e4a5b'
down_revision: Union[str, Sequence[str], None] = 'e5cd7029e8c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for stat in ('strength', 'agility', 'endurance', 'concentration'):
        op.add_column(
            'players',
            sa.Column(f'{stat}_progress', sa.Float(), nullable=False, server_default='0'),
        )


def downgrade() -> None:
    for stat in ('concentration', 'endurance', 'agility', 'strength'):
        op.drop_column('players', f'{stat}_progress')
