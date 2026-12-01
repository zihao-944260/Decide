from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..constants import PlanStatus
from ..repos import CommentRepository, CounterRepository, PlanRepository, VoteRepository
from ..timeutil import monotonic_ms, now_ms

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SchedulerConfig:
    time_budget_ms: int = 2200
    expire_batch_size: int = 100
    expire_max_rounds: int = 5
    reconcile_batch_size: int = 40


def expire_plans(
    session: Session,
    *,
    config: SchedulerConfig | None = None,
    started_at: int | None = None,
    now: int | None = None,
) -> dict:
    config = config or SchedulerConfig()
    started_at = monotonic_ms() if started_at is None else started_at
    now = now_ms() if now is None else now
    plans = PlanRepository(session)
    scanned = 0
    ended = 0
    rounds = 0
    truncated = False

    while rounds < config.expire_max_rounds:
        if monotonic_ms() - started_at > config.time_budget_ms:
            truncated = True
            break
        rows = plans.list_expirable(now, config.expire_batch_size)
        if not rows:
            break
        scanned += len(rows)
        ended += plans.mark_ended([row.id for row in rows], now)
        session.commit()
        rounds += 1
        if len(rows) < config.expire_batch_size:
            break

    if truncated:
        logger.warning("expirePlans truncated: scanned=%s ended=%s rounds=%s", scanned, ended, rounds)
    return {"scanned": scanned, "ended": ended, "rounds": rounds, "truncated": truncated}


def reconcile_counts(
    session: Session,
    *,
    config: SchedulerConfig | None = None,
    started_at: int | None = None,
) -> dict:
    config = config or SchedulerConfig()
    started_at = monotonic_ms() if started_at is None else started_at
    counters = CounterRepository(session)
    marker = counters.get_marker()
    scanned = 0
    fixed = 0
    batches = 0
    truncated = False
    plans = PlanRepository(session)
    votes = VoteRepository(session)
    comments = CommentRepository(session)

    while True:
        if monotonic_ms() - started_at > config.time_budget_ms:
            truncated = True
            break
        rows = plans.list_for_reconcile(marker, config.reconcile_batch_size)
        if not rows:
            break
        batches += 1
        for row in rows:
            marker = row.id
            scanned += 1
            real_votes = votes.count_all_types(row.id)
            comment_count = comments.count_normal(row.id)
            if (
                (row.vote_agree or 0) != real_votes["agree"]
                or (row.vote_disagree or 0) != real_votes["disagree"]
                or (row.comment_count or 0) != comment_count
            ):
                plans.set_counts(row.id, real_votes["agree"], real_votes["disagree"], comment_count)
                fixed += 1
            if monotonic_ms() - started_at > config.time_budget_ms:
                truncated = True
                break
        session.commit()
        counters.advance_marker(marker)
        if truncated:
            break
        if len(rows) < config.reconcile_batch_size:
            # 不满一批 = 已扫到集合尾部，把持久化游标复位成 ''（下一轮从头开始）
            marker = ""
            break

    # 与云函数对账口径一致：nextCursor 返回「本轮最后一个已处理的锚点」。
    # 截断时 = 断点，下一轮从此继续；恰好整批扫完时 = 末位 _id（诊断用途），
    # 持久化游标在下方复位成 ''，两者解耦，不能把 last anchor 抹成 ''。
    if not truncated:
        counters.advance_marker("")
    return {"scanned": scanned, "fixed": fixed, "batches": batches, "truncated": truncated, "nextCursor": marker}
