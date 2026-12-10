from fastapi import HTTPException
from sqlalchemy import delete, or_, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.models import WriteLimit


def limit_writes(
    db: Session,
    *,
    operation: str,
    profile_id: str,
    ip: str,
    profile_limit: int,
    ip_limit: int,
    window: int,
    now: int,
    lock_for_write: bool = True,
) -> None:
    prefix = f"{operation}:" if operation else ""
    # Other operation scopes may have different window lengths.
    db.execute(
        delete(WriteLimit).where(
            or_(WriteLimit.key.like(f"{prefix}profile:%"), WriteLimit.key.like(f"{prefix}ip:%")),
            WriteLimit.window_start <= now - window,
        )
    )
    rejected = []
    for key, limit in [
        (f"{prefix}profile:{profile_id}", profile_limit),
        (f"{prefix}ip:{ip}", ip_limit),
    ]:
        result = db.execute(
            insert(WriteLimit)
            .values(key=key, window_start=now, attempts=1)
            .on_conflict_do_update(
                index_elements=["key"], set_={"attempts": WriteLimit.attempts + 1}
            )
            .returning(WriteLimit.attempts, WriteLimit.window_start)
        ).one()
        if result.attempts > limit:
            rejected.append(max(1, result.window_start + window - now))
    db.commit()
    if rejected:
        raise HTTPException(
            429,
            "Слишком много запросов. Подождите перед повторной попыткой.",
            headers={"Retry-After": str(max(rejected))},
        )
    if lock_for_write:
        db.execute(text("BEGIN IMMEDIATE"))
