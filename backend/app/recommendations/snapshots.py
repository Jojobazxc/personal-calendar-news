import base64
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import RLock
from uuid import uuid4

from fastapi import HTTPException


def stale():
    return HTTPException(
        409,
        "Подборка изменилась или устарела. Обновите ленту.",
        headers={"X-Recommendations-Reset": "1"},
    )


@dataclass(frozen=True)
class Snapshot:
    token: str
    profile_id: str
    fingerprint: str
    computed_at: datetime
    expires_at: datetime
    items: list[dict]
    revision: int = 0


class SnapshotStore:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = RLock()

    def create(self, profile_id, fingerprint, now, items, settings, revision=0):
        with self.lock:
            self.entries = OrderedDict(
                (k, v) for k, v in self.entries.items() if v.expires_at > now
            )
            snapshot = Snapshot(
                str(uuid4()),
                profile_id,
                fingerprint,
                now,
                now + timedelta(seconds=settings.recommendations_snapshot_seconds),
                items,
                revision,
            )
            self.entries[snapshot.token] = snapshot
            own = [key for key, value in self.entries.items() if value.profile_id == profile_id]
            for key in own[: -settings.recommendations_snapshots_per_profile]:
                del self.entries[key]
            while len(self.entries) > settings.recommendations_snapshot_limit:
                self.entries.popitem(last=False)
            return snapshot

    def inspect(self, token, profile_id):
        with self.lock:
            snapshot = self.entries.get(token)
            if not snapshot or snapshot.profile_id != profile_id:
                raise stale()
            return snapshot

    def resolve(self, cursor, profile_id, fingerprint, now):
        try:
            token, offset = (
                base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode().split(":")
            )
            offset = int(offset)
        except (ValueError, UnicodeError) as exc:
            raise stale() from exc
        with self.lock:
            snapshot = self.entries.get(token)
            if (
                not snapshot
                or snapshot.profile_id != profile_id
                or snapshot.expires_at <= now
                or snapshot.fingerprint != fingerprint
                or not 0 < offset < len(snapshot.items)
            ):
                raise stale()
            self.entries.move_to_end(token)
            return snapshot, offset

    @staticmethod
    def cursor(snapshot, offset):
        return base64.urlsafe_b64encode(f"{snapshot.token}:{offset}".encode()).decode().rstrip("=")
