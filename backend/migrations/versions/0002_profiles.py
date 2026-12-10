"""Anonymous profiles, interest catalog and persistent creation limits."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    categories = op.create_table(
        "interest_categories",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("label", sa.String(80), nullable=False),
    )
    # Snapshot: future catalog changes belong in new migrations.
    op.bulk_insert(
        categories,
        [
            {"id": key, "label": label}
            for key, label in [
                ("technology", "Технологии"),
                ("cars", "Автомобили"),
                ("science", "Наука"),
                ("sports", "Спорт"),
                ("economy", "Экономика"),
                ("culture", "Культура"),
                ("travel", "Путешествия"),
                ("society", "Общество"),
                ("health", "Здоровье"),
            ]
        ],
    )
    op.create_table(
        "profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=True),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("name IS NULL OR length(name) <= 80", name="ck_profile_name"),
    )
    op.create_table(
        "profile_interests",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "category_id", sa.String(32), sa.ForeignKey("interest_categories.id"), primary_key=True
        ),
    )
    op.create_table(
        "profile_creation_limits",
        sa.Column("ip", sa.String(45), primary_key=True),
        sa.Column("window_start", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("profile_creation_limits")
    op.drop_table("profile_interests")
    op.drop_table("profiles")
    op.drop_table("interest_categories")
