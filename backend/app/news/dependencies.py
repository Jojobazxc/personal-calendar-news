from time import time
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_writes
from app.core.security import client_ip
from app.profile.dependencies import get_current_profile
from app.profile.models import Profile

Database = Annotated[Session, Depends(get_db)]
Current = Annotated[Profile, Depends(get_current_profile)]


def news_limit(operation):
    def check(request: Request, db: Database, profile: Current):
        settings = get_settings()
        limit_writes(
            db,
            operation=f"news_{operation}",
            profile_id=profile.id,
            ip=client_ip(request),
            profile_limit=getattr(settings, f"news_{operation}_profile_rate_limit"),
            ip_limit=getattr(settings, f"news_{operation}_ip_rate_limit"),
            window=60,
            now=int(time()),
            lock_for_write=False,
        )

    return check
