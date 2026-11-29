"""add_unique_schedule_constraints

Revision ID: 9640065d3490
Revises: 202e4d686563
Create Date: 2026-11-29 22:34:59.725484

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9640065d3490'
down_revision: Union[str, None] = '202e4d686563'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM schedules
            WHERE id NOT IN (
                SELECT MIN(id)
                FROM schedules
                GROUP BY elder_id, kind, COALESCE(medicine_id, -1), scheduled_time
            )
            """
        )
    )
    op.create_index(
        "uq_schedules_medicine_slot",
        "schedules",
        ["elder_id", "kind", "medicine_id", "scheduled_time"],
        unique=True,
        sqlite_where=sa.text("medicine_id IS NOT NULL"),
        postgresql_where=sa.text("medicine_id IS NOT NULL"),
    )
    op.create_index(
        "uq_schedules_checkin_slot",
        "schedules",
        ["elder_id", "kind", "scheduled_time"],
        unique=True,
        sqlite_where=sa.text("medicine_id IS NULL"),
        postgresql_where=sa.text("medicine_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_schedules_checkin_slot", table_name="schedules")
    op.drop_index("uq_schedules_medicine_slot", table_name="schedules")
