from __future__ import annotations

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column("id", String(191), primary_key=True)
    open_id: Mapped[str] = mapped_column("open_id", String(191), nullable=False, unique=True)
    nick_name: Mapped[str] = mapped_column("nick_name", String(30), nullable=False, default="")
    avatar_url: Mapped[str] = mapped_column("avatar_url", String(512), nullable=False, default="")
    status: Mapped[int] = mapped_column("status", Integer, nullable=False, default=0)
    stats: Mapped[dict] = mapped_column(
        "stats", JSON, nullable=False, default=lambda: {"created": 0, "joined": 0, "ongoing": 0}
    )
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column("updated_at", BigInteger, nullable=False)


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column("id", String(128), primary_key=True)
    open_id: Mapped[str] = mapped_column("open_id", String(191), nullable=False)
    title: Mapped[str] = mapped_column("title", String(40), nullable=False)
    summary: Mapped[str] = mapped_column("summary", String(60), nullable=False, default="")
    blocks: Mapped[list] = mapped_column("blocks", JSON, nullable=False)
    images: Mapped[list] = mapped_column("images", JSON, nullable=False, default=list)
    deadline: Mapped[int] = mapped_column("deadline", BigInteger, nullable=False, default=0)
    options_enabled: Mapped[bool] = mapped_column("options_enabled", Boolean, nullable=False, default=False)
    options: Mapped[list] = mapped_column("options", JSON, nullable=False, default=list)
    option_count: Mapped[int] = mapped_column("option_count", Integer, nullable=False, default=0)
    vote_agree: Mapped[int] = mapped_column("vote_agree", Integer, nullable=False, default=0)
    vote_disagree: Mapped[int] = mapped_column("vote_disagree", Integer, nullable=False, default=0)
    comment_count: Mapped[int] = mapped_column("comment_count", Integer, nullable=False, default=0)
    status: Mapped[int] = mapped_column("status", Integer, nullable=False, default=1)
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column("updated_at", BigInteger, nullable=False)

    __table_args__ = (
        Index("idx_plans_public_page", "status", "created_at", "id"),
        Index("idx_plans_author_page", "open_id", "status", "created_at", "id"),
        Index("idx_plans_expire", "status", "deadline", "id"),
        Index("idx_plans_reconcile", "status", "id"),
    )


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[str] = mapped_column("id", String(384), primary_key=True)
    plan_id: Mapped[str] = mapped_column("plan_id", String(128), nullable=False)
    open_id: Mapped[str] = mapped_column("open_id", String(191), nullable=False)
    type: Mapped[int] = mapped_column("type", Integer, nullable=False)
    option_id: Mapped[str | None] = mapped_column("option_id", String(64), nullable=True)
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column("updated_at", BigInteger, nullable=False)

    __table_args__ = (
        UniqueConstraint("plan_id", "open_id", name="uq_votes_plan_open"),
        Index("idx_votes_user_page", "open_id", "created_at", "id"),
        Index("idx_votes_plan_type", "plan_id", "type"),
    )


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[str] = mapped_column("id", String(128), primary_key=True)
    plan_id: Mapped[str] = mapped_column("plan_id", String(128), nullable=False)
    open_id: Mapped[str] = mapped_column("open_id", String(191), nullable=False)
    content: Mapped[str] = mapped_column("content", Text, nullable=False)
    seq: Mapped[int] = mapped_column("seq", BigInteger, nullable=False)
    status: Mapped[int] = mapped_column("status", Integer, nullable=False, default=0)
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)

    __table_args__ = (
        Index("idx_comments_plan_status_page", "plan_id", "status", "seq", "id"),
        Index("idx_comments_plan_page", "plan_id", "seq", "id"),
        Index("idx_comments_plan_count", "plan_id", "status"),
    )


class Participation(Base):
    __tablename__ = "participations"

    id: Mapped[str] = mapped_column("id", String(384), primary_key=True)
    open_id: Mapped[str] = mapped_column("open_id", String(191), nullable=False)
    plan_id: Mapped[str] = mapped_column("plan_id", String(128), nullable=False)
    last_action_at: Mapped[int] = mapped_column("last_action_at", BigInteger, nullable=False)
    types: Mapped[list] = mapped_column("types", JSON, nullable=False, default=list)

    __table_args__ = (
        UniqueConstraint("open_id", "plan_id", name="uq_participations_open_plan"),
        Index("idx_participations_user_page", "open_id", "last_action_at", "id"),
    )


class Counter(Base):
    __tablename__ = "counters"

    id: Mapped[str] = mapped_column("id", String(191), primary_key=True)
    value: Mapped[int] = mapped_column("value", BigInteger, nullable=False, default=0)
    marker: Mapped[str] = mapped_column("marker", String(191), nullable=False, default="")
    updated_at: Mapped[int] = mapped_column("updated_at", BigInteger, nullable=False, default=0)


class OptionVote(Base):
    __tablename__ = "option_votes"

    plan_id: Mapped[str] = mapped_column("plan_id", String(128), primary_key=True)
    option_id: Mapped[str] = mapped_column("option_id", String(64), primary_key=True)
    count: Mapped[int] = mapped_column("count", Integer, nullable=False, default=0)
