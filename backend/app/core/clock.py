import re
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BeforeValidator

from app.core.config import get_settings


def today() -> date:
    """A business date, never derived from a UTC timestamp on the client."""
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


def parse_calendar_date(value: object) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Календарная дата должна иметь формат YYYY-MM-DD.")
    return date.fromisoformat(value)


CalendarDate = Annotated[date, BeforeValidator(parse_calendar_date)]
