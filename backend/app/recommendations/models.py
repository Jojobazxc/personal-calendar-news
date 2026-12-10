from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class NewsReaction(Base):
    __tablename__ = "news_reactions"
    __table_args__ = (
        CheckConstraint("reaction IN ('like', 'dislike')", name="ck_news_reaction"),
        Index("ix_reaction_news", "news_id"),
    )
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    news_id: Mapped[str] = mapped_column(
        ForeignKey("news_articles.id", ondelete="CASCADE"), primary_key=True
    )
    reaction: Mapped[str] = mapped_column(String(7))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CategoryPreference(Base):
    __tablename__ = "category_preferences"
    __table_args__ = (
        CheckConstraint("likes_count >= 0", name="ck_preference_likes"),
        CheckConstraint("dislikes_count >= 0", name="ck_preference_dislikes"),
        CheckConstraint(
            "typeof(likes_count) = 'integer' AND typeof(dislikes_count) = 'integer'",
            name="ck_preference_integers",
        ),
    )
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[str] = mapped_column(ForeignKey("interest_categories.id"), primary_key=True)
    likes_count: Mapped[int] = mapped_column(default=0)
    dislikes_count: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
