"""Persist daily tarot choices and idempotent dice rolls."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tarot_draws",
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("calendar_date", sa.Date(), primary_key=True),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("position BETWEEN 1 AND 3", name="ck_tarot_position"),
        sa.CheckConstraint("card_id BETWEEN 0 AND 21", name="ck_tarot_card"),
    )
    op.create_table(
        "dice_rolls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("operation_id", sa.String(36), nullable=False),
        sa.Column("result", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "operation_id", name="uq_dice_profile_operation"),
        sa.CheckConstraint("result BETWEEN 1 AND 6", name="ck_dice_result"),
        sa.CheckConstraint("length(operation_id) = 36", name="ck_dice_operation_id"),
    )
    op.create_index("ix_dice_profile_latest", "dice_rolls", ["profile_id", "id"])


def downgrade():
    op.drop_table("dice_rolls")
    op.drop_table("tarot_draws")
