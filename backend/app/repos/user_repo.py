from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import User


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, open_id: str) -> User | None:
        return self.session.get(User, open_id)

    def map_by_open_ids(self, open_ids: list[str]) -> dict[str, User]:
        if not open_ids:
            return {}
        rows = self.session.scalars(select(User).where(User.open_id.in_(open_ids))).all()
        return {row.open_id: row for row in rows}

    def create(self, user: User) -> None:
        self.session.add(user)
        self.session.flush()

    def update(self, open_id: str, values: dict) -> None:
        user = self.get(open_id)
        if user is not None:
            for key, value in values.items():
                setattr(user, key, value)
            self.session.flush()
