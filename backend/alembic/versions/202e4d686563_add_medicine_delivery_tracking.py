"""add_medicine_delivery_tracking

Revision ID: 202e4d686563
Revises: f85b8b8af436
Create Date: 2026-11-29 21:05:46.975562

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.models.types


# revision identifiers, used by Alembic.
revision: str = '202e4d686563'
down_revision: Union[str, None] = 'f85b8b8af436'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('medicine_logs', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'delivery_status',
                sa.String(length=32),
                nullable=False,
                server_default='scheduled',
            )
        )
        batch_op.add_column(
            sa.Column('response_method', sa.String(length=16), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                'triggered_at',
                app.models.types.UTCDateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                'deferred_until',
                app.models.types.UTCDateTime(timezone=True),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table('medicine_logs', schema=None) as batch_op:
        batch_op.drop_column('deferred_until')
        batch_op.drop_column('triggered_at')
        batch_op.drop_column('response_method')
        batch_op.drop_column('delivery_status')
