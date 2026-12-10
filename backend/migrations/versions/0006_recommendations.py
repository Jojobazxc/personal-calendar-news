"""Current reactions and persistent category adaptation."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "profiles",
        sa.Column("adaptation_epoch", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "profiles",
        sa.Column(
            "recommendations_revision", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
    )
    op.create_table(
        "news_reactions",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "news_id",
            sa.String(36),
            sa.ForeignKey("news_articles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("reaction", sa.String(7), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reaction IN ('like', 'dislike')", name="ck_news_reaction"),
    )
    op.create_index("ix_reaction_news", "news_reactions", ["news_id"])
    op.create_table(
        "category_preferences",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "category_id", sa.String(32), sa.ForeignKey("interest_categories.id"), primary_key=True
        ),
        sa.Column("likes_count", sa.Integer(), nullable=False),
        sa.Column("dislikes_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("likes_count >= 0", name="ck_preference_likes"),
        sa.CheckConstraint("dislikes_count >= 0", name="ck_preference_dislikes"),
        sa.CheckConstraint(
            "typeof(likes_count) = 'integer' AND typeof(dislikes_count) = 'integer'",
            name="ck_preference_integers",
        ),
    )


def downgrade():
    op.drop_table("category_preferences")
    op.drop_table("news_reactions")
    op.drop_column("profiles", "recommendations_revision")
    op.drop_column("profiles", "adaptation_epoch")
