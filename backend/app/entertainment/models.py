from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TarotDraw(Base):
    __tablename__ = "tarot_draws"
    __table_args__ = (
        CheckConstraint("position BETWEEN 1 AND 3", name="ck_tarot_position"),
        CheckConstraint("card_id BETWEEN 0 AND 21", name="ck_tarot_card"),
    )
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    calendar_date: Mapped[date] = mapped_column(Date, primary_key=True)
    card_id: Mapped[int]
    position: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DiceRoll(Base):
    __tablename__ = "dice_rolls"
    __table_args__ = (
        UniqueConstraint("profile_id", "operation_id", name="uq_dice_profile_operation"),
        CheckConstraint("result BETWEEN 1 AND 6", name="ck_dice_result"),
        CheckConstraint("length(operation_id) = 36", name="ck_dice_operation_id"),
        Index("ix_dice_profile_latest", "profile_id", "id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    operation_id: Mapped[str] = mapped_column(String(36))
    result: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
