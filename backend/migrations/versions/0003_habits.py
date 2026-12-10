"""Versioned habit schedules, completions and persistent write limits."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "habits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("archived_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(title)) BETWEEN 1 AND 120", name="ck_habit_title"),
        sa.CheckConstraint(
            "description IS NULL OR length(description) <= 1000", name="ck_habit_description"
        ),
        sa.CheckConstraint(
            "archived_on IS NULL OR archived_on >= starts_on", name="ck_habit_activity"
        ),
    )
    op.create_index(
        "ix_habits_profile_activity", "habits", ["profile_id", "archived_on", "starts_on"]
    )
    op.create_table(
        "habit_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "habit_id",
            sa.String(36),
            sa.ForeignKey("habits.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("weekdays_mask", sa.Integer(), nullable=False),
        sa.UniqueConstraint("habit_id", "effective_from", name="uq_habit_schedule_date"),
        sa.CheckConstraint("weekdays_mask BETWEEN 1 AND 127", name="ck_schedule_mask"),
    )
    op.create_table(
        "habit_completions",
        sa.Column(
            "habit_id",
            sa.String(36),
            sa.ForeignKey("habits.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("completion_date", sa.Date(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "habit_write_limits",
        sa.Column("key", sa.String(90), primary_key=True),
        sa.Column("window_start", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_index("ix_habit_write_limits_window_start", "habit_write_limits", ["window_start"])


def downgrade():
    op.drop_table("habit_write_limits")
    op.drop_table("habit_completions")
    op.drop_table("habit_schedules")
    op.drop_table("habits")
