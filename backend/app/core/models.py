from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WriteLimit(Base):
    # Keep the existing physical table and habit keys, including live limit windows.
    __tablename__ = "habit_write_limits"
    key: Mapped[str] = mapped_column(String(90), primary_key=True)
    window_start: Mapped[int] = mapped_column(index=True)
    attempts: Mapped[int]
