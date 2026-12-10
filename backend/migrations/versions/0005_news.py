"""Shared current RSS articles and source update state."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "news_sources",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("feed_url", sa.String(2048), nullable=False, unique=True),
        sa.Column(
            "category_id", sa.String(), sa.ForeignKey("interest_categories.id"), nullable=False
        ),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(80)),
        sa.Column("etag", sa.String(1024)),
        sa.Column("last_modified", sa.String(256)),
    )
    op.create_table(
        "news_articles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_id", sa.String(64), sa.ForeignKey("news_sources.id"), nullable=False),
        sa.Column(
            "category_id", sa.String(), sa.ForeignKey("interest_categories.id"), nullable=False
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=False, unique=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(title) BETWEEN 1 AND 500", name="ck_news_title"),
    )
    op.create_index("ix_news_published", "news_articles", ["published_at"])
    op.create_index("ix_news_category_published", "news_articles", ["category_id", "published_at"])
    op.create_index("ix_news_source", "news_articles", ["source_id"])


def downgrade():
    op.drop_table("news_articles")
    op.drop_table("news_sources")
