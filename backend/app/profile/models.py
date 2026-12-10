from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Category(Base):
    __tablename__ = "interest_categories"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))


class ProfileInterest(Base):
    __tablename__ = "profile_interests"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[str] = mapped_column(ForeignKey("interest_categories.id"), primary_key=True)


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("name IS NULL OR length(name) <= 80", name="ck_profile_name"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    birth_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recommendations_revision: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    adaptation_epoch: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    interests: Mapped[list[Category]] = relationship(
        secondary="profile_interests", lazy="selectin", order_by="Category.id"
    )


class ProfileCreationLimit(Base):
    __tablename__ = "profile_creation_limits"
    ip: Mapped[str] = mapped_column(String(45), primary_key=True)
    window_start: Mapped[int]
    attempts: Mapped[int]
