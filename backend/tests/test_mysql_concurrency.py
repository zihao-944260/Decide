"""真实 InnoDB 并发用例（env-gated）。

只在一个真实的 MySQL 上跑：`DECIDE_DATABASE_URL` 必须是 `mysql(+pymysql)` DSN，否则整个
模块 skip（默认 SQLite/未配置时自动跳过，保证默认套件与 CI 安全）。

为什么必须有这一层：`vote_service._cast_once` / `comment_service.remove` 用
`with_for_update()` 做行锁、`CounterRepository.next_seq` 走 MySQL 方言的
`INSERT ... ON DUPLICATE KEY UPDATE`。SQLite 上 `FOR UPDATE` 是 no-op、且内存库走
StaticPool 单连接——审查标出的「真实行锁 + 唯一键 + 死锁重试」只有真 InnoDB 多连接
并发才能验证。这些用例直接调用 service 层（绕过限流/HTTP），每条线程一个独立连接，
复现多连接争用。

跑法（见 README / run_mysql_tests.sh）：
    DECIDE_DATABASE_URL='mysql+pymysql://user:pass@host:3306/db' pytest -q tests/test_mysql_concurrency.py
"""
from __future__ import annotations

import os
import threading
import uuid

import pytest

from app.config import Settings
from app.content_safety import build_content_safety
from app.constants import CommentStatus, ErrorCode, PlanStatus
from app.db.models import Comment, Plan, Vote
from app.db.session import Database
from app.errors import BizError
from app.schemas import (
    CommentCreatePayload,
    CommentRemovePayload,
    VoteSubmitPayload,
    parse_payload,
)
from app.services import comment_service, vote_service
from app.services.context import ServiceContext
from app.timeutil import now_ms

_DSN = os.environ.get("DECIDE_DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not _DSN.lower().startswith("mysql"),
    reason="concurrency test needs a real MySQL; set DECIDE_DATABASE_URL=mysql+pymysql://... (see run_mysql_tests.sh)",
)

THREADS = 8


def _database() -> tuple[Database, object]:
    settings = Settings(
        database_url=_DSN,
        db_auto_create=False,
        db_echo=False,
        auth_mode="header",
        scheduler_enabled=False,
        content_safety_mode="noop",
    )
    db = Database(settings)
    db.create_schema()  # 幂等 create_all；即便未先跑 run_mysql_tests 也保证表存在
    return db, build_content_safety(settings)


def _ctx(cs, factory, open_id: str) -> ServiceContext:
    return ServiceContext(open_id=open_id, started_at=now_ms(), content_safety=cs, session_factory=factory)


def _new_plan(db: Database, owner: str = "owner") -> str:
    pid = "conc-" + uuid.uuid4().hex
    now = now_ms()
    with db.session() as s:
        s.add(
            Plan(
                id=pid,
                open_id=owner,
                title="conc",
                summary="s",
                blocks=[{"id": "b1", "type": "text", "text": "x", "level": 1, "align": "left"}],
                images=[],
                deadline=0,
                options_enabled=False,
                options=[],
                option_count=0,
                vote_agree=0,
                vote_disagree=0,
                comment_count=0,
                status=PlanStatus.ONGOING,
                created_at=now,
                updated_at=now,
            )
        )
        s.commit()
    return pid


def _run_threads(fn) -> None:
    threads = [threading.Thread(target=fn, args=(i,)) for i in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def test_concurrent_votes_by_distinct_voters_no_lost_updates():
    """N 个不同 voter 并发给同一计划投票：全部成功、票数累加到 N（无丢失更新）。

    验证 `with_for_update` 行锁 + 原子 `vote_agree+1` 在真多连接下不丢更新。
    """
    db, cs = _database()
    pid = _new_plan(db)
    results: list[int] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        payload = parse_payload(VoteSubmitPayload, {"planId": pid, "type": 1})
        with db.session() as s:
            try:
                vote_service.submit(s, payload, _ctx(cs, db.session_factory, f"voter-{i}"))
                code = 0
            except BizError as e:
                code = int(e.code)
        with lock:
            results.append(code)

    _run_threads(worker)
    assert all(code == 0 for code in results), results
    with db.session() as s:
        assert s.query(Vote).filter(Vote.plan_id == pid).count() == THREADS
        plan = s.get(Plan, pid)
    assert plan.vote_agree == THREADS and plan.vote_disagree == 0


def test_concurrent_duplicate_votes_same_voter_are_idempotent():
    """同一 voter 并发 N 次投票：恰好 1 次成功、N-1 次 3003，库里只有 1 条 vote。

    验证 `with_for_update` + 幂等 PK（plan#openId 唯一）在真 InnoDB 多连接下成立。
    """
    db, cs = _database()
    pid = _new_plan(db)
    results: list[int] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        payload = parse_payload(VoteSubmitPayload, {"planId": pid, "type": 1})
        with db.session() as s:
            try:
                vote_service.submit(s, payload, _ctx(cs, db.session_factory, "same-voter"))
                code = 0
            except BizError as e:
                code = int(e.code)
        with lock:
            results.append(code)

    _run_threads(worker)
    assert results.count(0) == 1, results
    assert results.count(int(ErrorCode.DUPLICATED)) == THREADS - 1, results
    with db.session() as s:
        assert s.query(Vote).filter(Vote.plan_id == pid, Vote.open_id == "same-voter").count() == 1


def test_concurrent_comment_creates_yield_unique_seq():
    """N 个并发 comment.create：seq 全部唯一（counter 原子分配，真 InnoDB 多方言 upsert）。"""
    db, cs = _database()
    pid = _new_plan(db)
    seqs: list[int] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        payload = parse_payload(CommentCreatePayload, {"planId": pid, "content": f"c{i}"})
        with db.session() as s:
            data = comment_service.create(s, payload, _ctx(cs, db.session_factory, f"cmt-{i}"))
        with lock:
            seqs.append(data["comment"]["seq"])

    _run_threads(worker)
    assert len(seqs) == THREADS
    assert len(set(seqs)) == THREADS, seqs  # 关键不变量：seq 唯一
    with db.session() as s:
        normal = s.query(Comment).filter(Comment.plan_id == pid, Comment.status == CommentStatus.NORMAL).all()
    assert len(normal) == THREADS
    assert {c.seq for c in normal} == set(seqs)


def test_concurrent_duplicate_comment_remove_is_idempotent():
    """同一评论被并发 N 次删除：恰好 1 次成功、N-1 次 3003，最终 status=REMOVED。

    验证 `with_for_update` 在评论行上串行化「读 status → 翻 REMOVED」的 check-then-write。
    """
    db, cs = _database()
    pid = _new_plan(db)
    payload = parse_payload(CommentCreatePayload, {"planId": pid, "content": "target"})
    with db.session() as s:
        cid = comment_service.create(s, payload, _ctx(cs, db.session_factory, "cowner"))["comment"]["commentId"]

    results: list[int] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        rp = parse_payload(CommentRemovePayload, {"commentId": cid})
        with db.session() as s:
            try:
                comment_service.remove(s, rp, _ctx(cs, db.session_factory, "cowner"))
                code = 0
            except BizError as e:
                code = int(e.code)
        with lock:
            results.append(code)

    _run_threads(worker)
    assert results.count(0) == 1, results
    assert results.count(int(ErrorCode.DUPLICATED)) == THREADS - 1, results
    with db.session() as s:
        assert s.get(Comment, cid).status == CommentStatus.REMOVED
