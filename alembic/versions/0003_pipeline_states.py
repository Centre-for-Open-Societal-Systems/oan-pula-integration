"""pipeline states: sent, held_as_draft and pending_approval are active

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

OLD = "role <> 'land_update' AND state IN ('media_ready', 'ready', 'validated', 'waiting_for_head', 'write_failed')"
NEW = ("role <> 'land_update' AND state IN ('held_as_draft', 'media_ready', 'pending_approval', 'ready', "
       "'sent', 'validated', 'waiting_for_head', 'write_failed')")


def upgrade() -> None:
    op.drop_index('uq_submission_active_pula_id', table_name='submission')
    op.create_index('uq_submission_active_pula_id', 'submission', ['pula_id'], unique=True,
                    postgresql_where=sa.text(NEW))


def downgrade() -> None:
    op.drop_index('uq_submission_active_pula_id', table_name='submission')
    op.create_index('uq_submission_active_pula_id', 'submission', ['pula_id'], unique=True,
                    postgresql_where=sa.text(OLD))
