"""Videos postponed before their first request get their own status; stuck ones retried.

- "blocked" with no caption attempt: postponed by the circuit breaker, never refused by
  YouTube. Now "postponed", with no block time (it would extend everyone's pause).
- "pending" whose first transcript job failed (e.g. config.yaml unreadable before this
  version): nothing queued it again. Now in the retries, due at once.
"""

import uuid

import sqlalchemy as sa
from alembic import context, op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute(
        "UPDATE videos SET acquisition_status = 'postponed', last_blocked_at = NULL "
        "WHERE acquisition_status = 'blocked' AND transcript_attempts = 0"
    )
    if context.is_offline_mode():
        return  # `alembic upgrade --sql`: no data to read; those videos are retried by hand
    bind = op.get_bind()
    failed = {
        key
        for (key,) in bind.execute(
            sa.text("SELECT dedupe_key FROM jobs WHERE kind = 'transcript' AND state = 'failed'")
        )
    }
    for (video_id,) in bind.execute(
        sa.text("SELECT id FROM videos WHERE acquisition_status = 'pending'")
    ).all():
        # Keys hold the hyphenated UUID, whatever the database returns (e.g. 32-char hex).
        if f"transcript:{uuid.UUID(str(video_id))}" in failed:
            bind.execute(
                sa.text(
                    "UPDATE videos SET acquisition_status = 'temporary_error', "
                    "next_retry_at = CURRENT_TIMESTAMP, "
                    "last_error = 'Primo job dei sottotitoli fallito: riprovato' WHERE id = :id"
                ),
                {"id": video_id},
            )


def downgrade():
    op.execute(
        "UPDATE videos SET acquisition_status = 'blocked' WHERE acquisition_status = 'postponed'"
    )
