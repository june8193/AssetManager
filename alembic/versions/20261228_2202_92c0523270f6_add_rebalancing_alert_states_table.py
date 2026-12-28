"""동적 리밸런싱 알림 사이클 상태 테이블 추가 마이그레이션.

Revision ID: 92c0523270f6
Revises: f2f42145d023
Create Date: 2026-12-28 22:02:15.340615

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '92c0523270f6'
down_revision: Union[str, Sequence[str], None] = 'f2f42145d023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """스키마를 업그레이드합니다."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table('rebalancing_alert_states'):
        op.create_table(
            'rebalancing_alert_states',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('active_confirmed_stage', sa.Integer(), nullable=False),
            sa.Column('notified_initial_stage', sa.Integer(), nullable=False),
            sa.Column('notified_confirmed_stage', sa.Integer(), nullable=False),
            sa.Column('last_initial_alert_date', sa.Date(), nullable=True),
            sa.Column('last_checked_market_date', sa.Date(), nullable=True),
            sa.Column('last_event_type', sa.String(length=32), nullable=True),
            sa.Column('last_event_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint('id', name=op.f('pk_rebalancing_alert_states')),
        )
        with op.batch_alter_table('rebalancing_alert_states', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_rebalancing_alert_states_id'), ['id'], unique=False)


def downgrade() -> None:
    """스키마를 다운그레이드합니다."""
    with op.batch_alter_table('rebalancing_alert_states', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_rebalancing_alert_states_id'))

    op.drop_table('rebalancing_alert_states')
