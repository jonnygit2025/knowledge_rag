"""Knowledge graph built by the LLM: nodes, typed edges, evidence with quotes, areas.

Derived data (like the Qdrant index): it can be dropped and rebuilt with `knowledge-rag graph
build`. Not bound by the immutability triggers of the canonical tables.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"

UUID = sa.Uuid()
JSON = postgresql.JSONB()
TS = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "kg_extractions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("version_id", UUID, sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("extractor_version", sa.String(50), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("stats", JSON, nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("version_id", "extractor_version"),
    )
    op.create_index("ix_kg_extractions_document_id", "kg_extractions", ["document_id"])
    op.create_index("ix_kg_extractions_version_id", "kg_extractions", ["version_id"])
    op.create_table(
        "kg_communities",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "kg_nodes",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("node_type", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("aliases", JSON, nullable=False),
        sa.Column("area", sa.Text()),
        sa.Column(
            "community_id", UUID, sa.ForeignKey("kg_communities.id", ondelete="SET NULL")
        ),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_kg_nodes_node_type", "kg_nodes", ["node_type"])
    op.create_index("ix_kg_nodes_community_id", "kg_nodes", ["community_id"])
    op.create_table(
        "kg_edges",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("source_id", UUID, sa.ForeignKey("kg_nodes.id"), nullable=False),
        sa.Column("predicate", sa.String(50), nullable=False),
        sa.Column("target_id", UUID, sa.ForeignKey("kg_nodes.id"), nullable=False),
        sa.UniqueConstraint("source_id", "predicate", "target_id"),
    )
    op.create_index("ix_kg_edges_source_id", "kg_edges", ["source_id"])
    op.create_index("ix_kg_edges_target_id", "kg_edges", ["target_id"])
    op.create_table(
        "kg_evidence",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "extraction_id",
            UUID,
            sa.ForeignKey("kg_extractions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("chunk_id", UUID, sa.ForeignKey("chunks.id"), nullable=False),
        sa.Column("node_id", UUID, sa.ForeignKey("kg_nodes.id")),
        sa.Column("edge_id", UUID, sa.ForeignKey("kg_edges.id")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("start_seconds", sa.Float()),
        sa.Column("confidence", sa.String(20), nullable=False),
        sa.Column("area", sa.Text()),
    )
    for column in ("extraction_id", "document_id", "node_id", "edge_id"):
        op.create_index(f"ix_kg_evidence_{column}", "kg_evidence", [column])


def downgrade():
    for table in ("kg_evidence", "kg_edges", "kg_nodes", "kg_communities", "kg_extractions"):
        op.drop_table(table)
