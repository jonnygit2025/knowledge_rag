"""Transcript retries: attempts and next retry time per video (YouTube IP blocks)."""

import uuid

import sqlalchemy as sa
from alembic import context, op

revision = "0004"
down_revision = "0003"

TS = sa.DateTime(timezone=True)


def upgrade():
    op.add_column(
        "videos",
        sa.Column("transcript_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("videos", sa.Column("last_attempt_at", TS))
    op.add_column("videos", sa.Column("next_retry_at", TS))
    op.create_index("ix_videos_acquisition_status", "videos", ["acquisition_status"])
    # Videos blocked before this migration: one attempt done, due for a retry now.
    op.execute(
        "UPDATE videos SET transcript_attempts = 1, next_retry_at = CURRENT_TIMESTAMP "
        "WHERE acquisition_status = 'blocked'"
    )
    # Videos left after an unexpected error: the same, unless their transcript job is still
    # retrying on its own (a second request at the same time would be a duplicate).
    # A "running" job counts only if it will run again: lease still valid, or attempts left
    # (one abandoned at its last attempt is never resumed).
    if context.is_offline_mode():
        return  # `alembic upgrade --sql`: no data to read; those videos are retried by hand
    from knowledge_rag.config import settings

    bind = op.get_bind()
    active = {
        key
        for (key,) in bind.execute(
            sa.text(
                "SELECT dedupe_key FROM jobs WHERE kind = 'transcript' AND ("
                "state IN ('pending', 'retry') OR (state = 'running' AND "
                "(lease_until > CURRENT_TIMESTAMP OR attempts < :limit)))"
            ),
            {"limit": settings().max_job_attempts},
        )
    }
    for (video_id,) in bind.execute(
        sa.text("SELECT id FROM videos WHERE acquisition_status = 'temporary_error'")
    ).all():
        # Keys hold the hyphenated UUID, whatever the database returns (e.g. 32-char hex).
        if f"transcript:{uuid.UUID(str(video_id))}" not in active:
            bind.execute(
                sa.text(
                    "UPDATE videos SET transcript_attempts = 1, "
                    "next_retry_at = CURRENT_TIMESTAMP WHERE id = :id"
                ),
                {"id": video_id},
            )


def downgrade():
    op.drop_index("ix_videos_acquisition_status", table_name="videos")
    op.drop_column("videos", "next_retry_at")
    op.drop_column("videos", "last_attempt_at")
    op.drop_column("videos", "transcript_attempts")
