"""move weapon equipped slot to main_hand

Revision ID: a7b8c9d0e1f2
Revises: 9f1c2d3e4a5b
Create Date: 2026-12-26 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'a7b8c9d0e1f2'
down_revision: Union[str, Sequence[str], None] = '9f1c2d3e4a5b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE equipment_slots SET slot = 'main_hand' WHERE slot = 'weapon'")


def downgrade() -> None:
    op.execute("UPDATE equipment_slots SET slot = 'weapon' WHERE slot = 'main_hand'")
