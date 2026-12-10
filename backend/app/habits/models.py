from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Habit(Base):
    __tablename__ = "habits"
    __table_args__ = (
        CheckConstraint("length(trim(title)) BETWEEN 1 AND 120", name="ck_habit_title"),
        CheckConstraint(
            "description IS NULL OR length(description) <= 1000", name="ck_habit_description"
        ),
        CheckConstraint(
            "archived_on IS NULL OR archived_on >= starts_on", name="ck_habit_activity"
        ),
        Index("ix_habits_profile_activity", "profile_id", "archived_on", "starts_on"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    starts_on: Mapped[date] = mapped_column(Date)
    archived_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    schedules: Mapped[list["HabitSchedule"]] = relationship(
        order_by="HabitSchedule.effective_from", lazy="raise", cascade="all, delete-orphan"
    )


class HabitSchedule(Base):
    __tablename__ = "habit_schedules"
    __table_args__ = (
        UniqueConstraint("habit_id", "effective_from", name="uq_habit_schedule_date"),
        CheckConstraint("weekdays_mask BETWEEN 1 AND 127", name="ck_schedule_mask"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[str] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"))
    effective_from: Mapped[date] = mapped_column(Date)
    weekdays_mask: Mapped[int]


class HabitCompletion(Base):
    __tablename__ = "habit_completions"
    habit_id: Mapped[str] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"), primary_key=True
    )
    completion_date: Mapped[date] = mapped_column(Date, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
