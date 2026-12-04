"""Radar phase 2: events, event membership, weekly digests and sent notifications."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"

TS = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("first_week", sa.String(8), nullable=False, index=True),
        sa.Column("last_week", sa.String(8), nullable=False, index=True),
        sa.Column("explanation", postgresql.JSONB(), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("input_hash", sa.String(64)),
        sa.Column("model", sa.String(100)),
        sa.Column("prompt_version", sa.String(50)),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_table(
        "event_items",
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("events.id"), nullable=False, index=True),
        sa.Column("week", sa.String(8), nullable=False, index=True),
        sa.Column("rank", sa.Integer(), nullable=False),
    )
    op.create_table(
        "digests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("week", sa.String(8), nullable=False, unique=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("event_slugs", postgresql.JSONB(), nullable=False),
        sa.Column("model", sa.String(100)),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("week", sa.String(8), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("sent_at", TS),
        sa.Column("last_error", sa.Text()),
        sa.UniqueConstraint("week", "channel", "recipient"),
    )


def downgrade():
    op.drop_table("notifications")
    op.drop_table("digests")
    op.drop_table("event_items")
    op.drop_table("events")
