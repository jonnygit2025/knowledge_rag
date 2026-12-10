"""Time of each video's latest YouTube block, kept when its status changes.

The pause after a block is computed from it: when the most recently blocked video becomes
ready (e.g. through Whisper), the pause must not end.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column("videos", sa.Column("last_blocked_at", sa.DateTime(timezone=True)))
    # Videos blocked when upgrading: their latest attempt if known. Videos blocked before 0004
    # have none and get "now": on purpose, a pause of transcript_retry.cooldown_hours right
    # after the upgrade (the block may still be active), instead of asking YouTube at once
    # for all of them. New videos also wait for that pause.
    op.execute(
        "UPDATE videos SET last_blocked_at = COALESCE(last_attempt_at, CURRENT_TIMESTAMP) "
        "WHERE acquisition_status = 'blocked'"
    )


def downgrade():
    op.drop_column("videos", "last_blocked_at")
