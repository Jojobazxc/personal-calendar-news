from ipaddress import ip_address, ip_network
from time import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.profile.models import ProfileCreationLimit


def check_csrf(request: Request) -> None:
    settings = get_settings()
    if (
        request.headers.get("origin") not in settings.allowed_origins
        or request.headers.get("x-journal-request") != "1"
    ):
        raise HTTPException(403, "Запрос отклонён: недопустимый источник.")


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        address = ip_address(peer)
        trusted = any(address in ip_network(net) for net in get_settings().trusted_proxy_networks)
        if trusted and request.headers.get("x-real-ip"):
            return str(ip_address(request.headers["x-real-ip"]))
        return str(address)
    except ValueError:
        return peer


def limit_profile_creation(request: Request, db: Annotated[Session, Depends(get_db)]) -> None:
    settings = get_settings()
    now = int(time())
    window = settings.profile_rate_window_seconds
    cutoff = now - window
    table = ProfileCreationLimit
    db.execute(delete(table).where(table.window_start <= cutoff))
    statement = insert(table).values(ip=client_ip(request), window_start=now, attempts=1)
    statement = statement.on_conflict_do_update(
        index_elements=[table.ip], set_={"attempts": table.attempts + 1}
    ).returning(table.attempts, table.window_start)
    attempts, start = db.execute(statement).one()
    db.commit()
    if attempts > settings.profile_rate_limit:
        raise HTTPException(
            429,
            "Слишком много попыток. Попробуйте позже.",
            headers={"Retry-After": str(max(1, start + window - now))},
        )
