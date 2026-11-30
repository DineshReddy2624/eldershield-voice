"""add_adult_notifications_and_medicine_response_fields

Revision ID: a7c3e91f2b04
Revises: 9640065d3490
Create Date: 2026-11-30 08:58:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7c3e91f2b04"
down_revision: Union[str, Sequence[str], None] = "9640065d3490"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("adult_notifications"):
        op.create_table(
            "adult_notifications",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("elder_id", sa.Integer(), sa.ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False),
            sa.Column("medicine_log_id", sa.Integer(), sa.ForeignKey("medicine_logs.id", ondelete="SET NULL"), nullable=True),
            sa.Column("schedule_id", sa.Integer(), nullable=True),
            sa.Column("event_type", sa.String(length=48), nullable=False),
            sa.Column("elder_name", sa.String(length=120), nullable=False),
            sa.Column("medicine_name", sa.String(length=120), nullable=True),
            sa.Column("original_transcript", sa.Text(), nullable=True),
            sa.Column("elder_language", sa.String(length=16), nullable=False, server_default="en"),
            sa.Column("translated_message", sa.Text(), nullable=False),
            sa.Column("adult_language", sa.String(length=16), nullable=False, server_default="en"),
            sa.Column("translation_available", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("detected_intent", sa.String(length=64), nullable=True),
            sa.Column("medicine_status", sa.String(length=32), nullable=True),
            sa.Column("next_reminder_at", sa.DateTime(), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("dedupe_key", sa.String(length=128), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("dedupe_key", name="uq_adult_notifications_dedupe_key"),
        )
        op.create_index("ix_adult_notifications_elder_id", "adult_notifications", ["elder_id"])
        op.create_index("ix_adult_notifications_elder_created", "adult_notifications", ["elder_id", "created_at"])

    existing_cols = {c["name"] for c in inspector.get_columns("medicine_logs")}
    if "last_response_text" not in existing_cols:
        op.add_column("medicine_logs", sa.Column("last_response_text", sa.String(length=500), nullable=True))
    if "last_response_language" not in existing_cols:
        op.add_column("medicine_logs", sa.Column("last_response_language", sa.String(length=16), nullable=True))
    if "last_translated_response" not in existing_cols:
        op.add_column("medicine_logs", sa.Column("last_translated_response", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("medicine_logs", "last_translated_response")
    op.drop_column("medicine_logs", "last_response_language")
    op.drop_column("medicine_logs", "last_response_text")
    op.drop_index("ix_adult_notifications_elder_created", table_name="adult_notifications")
    op.drop_index("ix_adult_notifications_elder_id", table_name="adult_notifications")
    op.drop_table("adult_notifications")
