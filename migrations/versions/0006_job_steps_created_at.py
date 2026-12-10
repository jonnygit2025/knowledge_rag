"""Index on job_steps.created_at: the transcriber checks recent audio-download blocks."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_index("ix_job_steps_created_at", "job_steps", ["created_at"])


def downgrade():
    op.drop_index("ix_job_steps_created_at", table_name="job_steps")
