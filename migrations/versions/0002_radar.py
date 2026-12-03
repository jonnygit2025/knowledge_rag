"""Radar: followed feeds, news items, model enrichments and euro cost tracking."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"

TS = sa.DateTime(timezone=True)


def upgrade():
    op.add_column("provider_calls", sa.Column("cost_eur", sa.Float(), nullable=True))
    op.add_column("provider_calls", sa.Column("purpose", sa.String(60), nullable=True))
    op.create_table(
        "source_feeds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("url", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_checked_at", TS),
        sa.Column("last_error", sa.Text()),
    )
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("item_key", sa.Text(), nullable=False, unique=True),
        sa.Column("kind", sa.String(30), nullable=False, index=True),
        sa.Column(
            "document_id", sa.Uuid(), sa.ForeignKey("documents.id"), nullable=False, index=True
        ),
        sa.Column("feed_id", sa.Uuid(), sa.ForeignKey("source_feeds.id")),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("text", sa.Text()),
        sa.Column("source_name", sa.Text(), nullable=False),
        sa.Column("published_at", TS, index=True),
        sa.Column("first_seen_at", TS, nullable=False),
        sa.Column("state", sa.String(30), nullable=False, index=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False),
    )
    op.create_table(
        "enrichments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), nullable=False, index=True),
        sa.Column("version_id", sa.Uuid(), sa.ForeignKey("document_versions.id")),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("novelty", sa.String(30), nullable=False),
        sa.Column("topics", postgresql.JSONB(), nullable=False),
        sa.Column("entities", postgresql.JSONB(), nullable=False),
        sa.Column("main_entity", sa.Text()),
        sa.Column("relevance", sa.Float(), nullable=False, index=True),
        sa.Column("relevance_reason", sa.Text(), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(50), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("item_id", "prompt_version", "model"),
    )


def downgrade():
    op.drop_table("enrichments")
    op.drop_table("items")
    op.drop_table("source_feeds")
    op.drop_column("provider_calls", "purpose")
    op.drop_column("provider_calls", "cost_eur")
