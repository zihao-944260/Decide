from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.constants import CommentStatus, PlanStatus, UserStatus
from app.db.models import Comment, Counter, OptionVote, Participation, Plan, User, Vote
from app.scheduler.jobs import SchedulerConfig, expire_plans, reconcile_counts
from app.timeutil import monotonic_ms
from conftest import call, create_plan, plan_payload


def _session(client):
    return client.app.state.database.session()


def _add_plan(session, plan_id: str, *, open_id: str = "author", status: int = PlanStatus.ONGOING,
              deadline: int = 0, created_at: int | None = None, updated_at: int | None = None,
              vote_agree: int = 0, vote_disagree: int = 0, comment_count: int = 0) -> Plan:
    now = int(time.time() * 1000)
    plan = Plan(
        id=plan_id,
        open_id=open_id,
        title=f"plan-{plan_id}",
        summary="summary",
        blocks=[{"id": "b1", "type": "text", "text": "body", "level": 1, "align": "left"}],
        images=[],
        deadline=deadline,
        options_enabled=False,
        options=[],
        option_count=0,
        vote_agree=vote_agree,
        vote_disagree=vote_disagree,
        comment_count=comment_count,
        status=status,
        created_at=now if created_at is None else created_at,
        updated_at=now if updated_at is None else updated_at,
    )
    session.add(plan)
    session.flush()
    return plan


def _assert_envelope(body: dict) -> None:
    assert set(body) == {"code", "message", "data", "serverTime"}
    assert isinstance(body["code"], int)
    assert isinstance(body["message"], str)
    assert isinstance(body["serverTime"], int) and body["serverTime"] > 0


def test_independent_envelope_shape_on_success_and_failure(client):
    success = call(client, "user", "login", {}, "envelope-user").json()
    failure = call(client, "user", "stats", open_id=None).json()
    invalid = call(client, "user", "updateProfile", {"nickName": " ", "avatarUrl": "https://x"}, "envelope-user").json()
    for body in (success, failure, invalid):
        _assert_envelope(body)
    assert success["code"] == 0 and success["message"] == "ok"
    assert failure["code"] == 1002
    assert invalid["code"] == 1001


def test_invalid_page_size_and_image_file_id_contract(client):
    assert call(client, "user", "login", {}, "author").json()["code"] == 0

    invalid_avatar = call(client, "user", "login", {"avatarUrl": "http://example.com/a.png"}, "avatar-user").json()
    assert invalid_avatar["code"] == 1001

    invalid_plan_image = call(
        client,
        "plan",
        "create",
        plan_payload(images=["https://example.com/a.png"]),
        "author",
    ).json()
    assert invalid_plan_image["code"] == 1001

    invalid_block_image = call(
        client,
        "plan",
        "create",
        plan_payload(
            blocks=[
                {
                    "id": "img1",
                    "type": "image",
                    "fileID": "https://example.com/a.png",
                    "w": 1,
                    "h": 1,
                }
            ]
        ),
        "author",
    ).json()
    assert invalid_block_image["code"] == 1001

    invalid_page_size = call(client, "plan", "list", {"pageSize": "not-a-number"}, "viewer").json()
    assert invalid_page_size["code"] == 1001
    fallback_page_size = call(client, "plan", "list", {"pageSize": 0}, "viewer").json()
    assert fallback_page_size["code"] == 0


def test_plan_deadline_must_be_integer(client):
    # 契约收紧：deadline 语义为 epoch-ms 整数（0=不限），列已统一 BIGINT。
    assert call(client, "user", "login", {}, "author").json()["code"] == 0
    now = int(time.time() * 1000)

    # 整数 deadline（Date.now() 量级、未来）与 0（不限）都正常接受
    ok_future = call(client, "plan", "create", plan_payload(deadline=now + 3_600_000), "author").json()
    assert ok_future["code"] == 0
    ok_zero = call(client, "plan", "create", plan_payload(deadline=0), "author").json()
    assert ok_zero["code"] == 0

    # 小数 deadline → 1001（create 与 update 共用 resolve_deadline 这一 choke point）
    fractional_create = call(
        client, "plan", "create", plan_payload(deadline=now + 3_600_000 + 0.5), "author"
    ).json()
    assert fractional_create["code"] == 1001
    assert "整数" in fractional_create["message"]

    plan_id = ok_future["data"]["planId"]
    fractional_update = call(
        client,
        "plan",
        "update",
        {"planId": plan_id, **plan_payload(deadline=now + 7_200_000 + 0.25)},
        "author",
    ).json()
    assert fractional_update["code"] == 1001


def test_missing_user_documents_and_user_status_rules(client):
    missing_create = call(client, "plan", "create", plan_payload(), "ghost-author").json()
    assert missing_create["code"] == 1002

    plan_id = create_plan(client)
    with _session(client) as session:
        session.delete(session.get(User, "author"))
        session.commit()
    missing_update = call(
        client,
        "plan",
        "update",
        {"planId": plan_id, **plan_payload(title="updated")},
        "author",
    ).json()
    assert missing_update["code"] == 1002

    # Source update.ts awaits requireWritableUser together with getLivePlan before
    # asserting authorship, so a missing user document is 1002 even for a non-author.
    missing_non_author_update = call(
        client,
        "plan",
        "update",
        {"planId": plan_id, **plan_payload(title="updated")},
        "missing-non-author",
    ).json()
    assert missing_non_author_update["code"] == 1002

    assert call(client, "user", "login", {}, "muted").json()["code"] == 0
    assert call(client, "user", "login", {}, "banned").json()["code"] == 0
    with _session(client) as session:
        session.get(User, "muted").status = UserStatus.MUTED
        session.get(User, "banned").status = UserStatus.BANNED
        session.commit()

    muted_create = call(client, "plan", "create", plan_payload(), "muted").json()
    assert muted_create["code"] == 2001
    muted_profile = call(
        client,
        "user",
        "updateProfile",
        {"nickName": "muted", "avatarUrl": "https://example.com/a.png"},
        "muted",
    ).json()
    assert muted_profile["code"] == 0
    banned_login = call(client, "user", "login", {}, "banned").json()
    assert banned_login["code"] == 2001
    assert banned_login["data"]["userInfo"]["openId"] == "banned"


def test_plan_update_by_logged_in_non_author_returns_forbidden(client):
    # 对照上一条 missing_non_author_update（无 users 文档 → 1002）：这里 "bob" 已登录、
    # 有 users 文档且正常态，requireWritableUser 通过，落到 assertAuthor → 2001。
    # 锁死 Fix 1 的判定顺序：1002（缺文档）先判、2001（越权）后判；已登录的非作者
    # 必须仍是 2001 而非 1002，防止后续把 1002 判定挪到 assertAuthor 之后而回退。
    plan_id = create_plan(client)
    assert call(client, "user", "login", {}, "bob").json()["code"] == 0
    forbidden = call(
        client,
        "plan",
        "update",
        {"planId": plan_id, **plan_payload(title="越权")},
        "bob",
    ).json()
    assert forbidden["code"] == 2001


def test_lazy_expired_plan_blocks_vote_comment_and_update_but_not_reads(client):
    plan_id = create_plan(client)
    with _session(client) as session:
        plan = session.get(Plan, plan_id)
        plan.deadline = int(time.time() * 1000) - 1
        session.commit()

    assert call(client, "vote", "submit", {"planId": plan_id, "type": 1}, "voter").json()["code"] == 3002
    assert call(client, "comment", "create", {"planId": plan_id, "content": "late"}, "commenter").json()["code"] == 3002
    assert call(
        client,
        "plan",
        "update",
        {"planId": plan_id, **plan_payload(title="late update")},
        "author",
    ).json()["code"] == 3002

    detail = call(client, "plan", "detail", {"planId": plan_id}, "viewer").json()
    assert detail["code"] == 0 and detail["data"]["status"] == PlanStatus.ENDED
    comments = call(client, "comment", "list", {"planId": plan_id}, "viewer").json()
    assert comments["code"] == 0 and comments["data"]["list"] == []


def test_option_vote_persists_type_zero_and_duplicate_returns_authoritative_option_counts(client):
    plan_id = create_plan(
        client,
        optionsEnabled=True,
        options=[
            {"id": "a", "name": "甲", "image": "", "order": 0},
            {"id": "b", "name": "乙", "image": "", "order": 1},
        ],
    )
    first = call(
        client,
        "vote",
        "submit",
        {"planId": plan_id, "optionId": "a", "type": "ignored-invalid-type"},
        "voter",
    ).json()
    assert first["code"] == 0
    assert first["data"]["myVote"] == 0
    assert first["data"]["myOption"] == "a"
    assert [option["count"] for option in first["data"]["options"]] == [1, 0]

    with _session(client) as session:
        vote = session.get(Vote, f"{plan_id}#voter")
        assert vote is not None
        assert vote.type == 0
        assert vote.option_id == "a"

    duplicate = call(client, "vote", "submit", {"planId": plan_id, "optionId": "b"}, "voter").json()
    assert duplicate["code"] == 3003
    assert duplicate["data"]["votes"] == {"agree": 0, "disagree": 0}
    assert duplicate["data"]["myVote"] == 0
    assert duplicate["data"]["myOption"] == "a"
    assert [option["count"] for option in duplicate["data"]["options"]] == [1, 0]


def test_comment_sequence_and_comment_author_delete(client):
    plan_id = create_plan(client)
    created = [
        call(client, "comment", "create", {"planId": plan_id, "content": f"comment-{index}"}, "commenter").json()["data"]["comment"]
        for index in range(3)
    ]
    assert [comment["seq"] for comment in created] == [1, 2, 3]

    removed = call(client, "comment", "remove", {"commentId": created[1]["commentId"]}, "commenter").json()
    assert removed["code"] == 0 and removed["data"] == {"ok": True}
    listed = call(client, "comment", "list", {"planId": plan_id}, "viewer").json()["data"]["list"]
    assert [comment["seq"] for comment in listed] == [1, 2, 3]
    assert listed[1]["status"] == CommentStatus.REMOVED
    assert listed[1]["content"] == ""
    detail = call(client, "plan", "detail", {"planId": plan_id}, "viewer").json()
    assert detail["data"]["commentCount"] == 2
    assert call(client, "comment", "remove", {"commentId": created[1]["commentId"]}, "commenter").json()["code"] == 3003
    assert call(client, "comment", "remove", {"commentId": "missing"}, "commenter").json()["code"] == 3001


def test_plan_pagination_uses_created_at_then_id_desc(client):
    assert call(client, "user", "login", {}, "author").json()["code"] == 0
    with _session(client) as session:
        for plan_id in ("a", "b", "c"):
            _add_plan(session, plan_id, created_at=1_000_000)
        session.commit()

    first = call(client, "plan", "list", {"pageSize": 1}, "viewer").json()["data"]
    second = call(client, "plan", "list", {"pageSize": 1, "cursor": first["nextCursor"]}, "viewer").json()["data"]
    third = call(client, "plan", "list", {"pageSize": 1, "cursor": second["nextCursor"]}, "viewer").json()["data"]
    assert [first["list"][0]["planId"], second["list"][0]["planId"], third["list"][0]["planId"]] == ["c", "b", "a"]
    assert third["hasMore"] is False and third["nextCursor"]


def test_comment_pagination_uses_seq_then_id_asc(client):
    assert call(client, "user", "login", {}, "author").json()["code"] == 0
    with _session(client) as session:
        plan = _add_plan(session, "p1")
        for comment_id in ("c", "a", "b"):
            session.add(
                Comment(
                    id=comment_id,
                    plan_id=plan.id,
                    open_id="commenter",
                    content=comment_id,
                    seq=1,
                    status=CommentStatus.NORMAL,
                    created_at=1,
                )
            )
        session.commit()

    first = call(client, "comment", "list", {"planId": "p1", "pageSize": 1}, "viewer").json()["data"]
    second = call(client, "comment", "list", {"planId": "p1", "pageSize": 1, "cursor": first["nextCursor"]}, "viewer").json()["data"]
    third = call(client, "comment", "list", {"planId": "p1", "pageSize": 1, "cursor": second["nextCursor"]}, "viewer").json()["data"]
    assert [first["list"][0]["commentId"], second["list"][0]["commentId"], third["list"][0]["commentId"]] == ["a", "b", "c"]
    assert third["hasMore"] is False and third["nextCursor"]


def test_joined_pagination_uses_last_action_at_then_participation_id_desc(client):
    assert call(client, "user", "login", {}, "viewer").json()["code"] == 0
    with _session(client) as session:
        for plan_id in ("p1", "p2", "p3"):
            _add_plan(session, plan_id)
            session.add(
                Participation(
                    id=f"viewer#{plan_id}",
                    open_id="viewer",
                    plan_id=plan_id,
                    last_action_at=1_000_000,
                    types=["vote"],
                )
            )
        session.commit()

    first = call(client, "plan", "myList", {"filter": "joined", "pageSize": 1}, "viewer").json()["data"]
    second = call(client, "plan", "myList", {"filter": "joined", "pageSize": 1, "cursor": first["nextCursor"]}, "viewer").json()["data"]
    third = call(client, "plan", "myList", {"filter": "joined", "pageSize": 1, "cursor": second["nextCursor"]}, "viewer").json()["data"]
    assert [first["list"][0]["planId"], second["list"][0]["planId"], third["list"][0]["planId"]] == ["p3", "p2", "p1"]
    assert third["hasMore"] is False and third["nextCursor"]


def test_plan_page_size_is_capped_at_twenty(client):
    assert call(client, "user", "login", {}, "author").json()["code"] == 0
    with _session(client) as session:
        for index in range(25):
            _add_plan(session, f"p{index:02d}")
        session.commit()
    page = call(client, "plan", "list", {"pageSize": 999}, "viewer").json()["data"]
    assert len(page["list"]) == 20
    assert page["hasMore"] is True


def test_rate_limit_is_per_action_and_reads_are_unlimited(client):
    for _ in range(5):
        assert call(client, "user", "login", {}, "limited").json()["code"] == 0
    assert call(client, "user", "login", {}, "limited").json()["code"] == 4001
    assert call(client, "user", "login", {}, "other-user").json()["code"] == 0

    for _ in range(10):
        assert call(client, "user", "stats", {}, "limited").json()["code"] == 0

    # Quota is keyed by action as well as openId, so a different write action is allowed.
    profile = call(
        client,
        "user",
        "updateProfile",
        {"nickName": "limited", "avatarUrl": "https://example.com/a.png"},
        "limited",
    ).json()
    assert profile["code"] == 0


def test_expire_plans_batches_max_rounds_and_only_moves_expired_ongoing(client):
    now = int(time.time() * 1000)
    with _session(client) as session:
        for index in range(5):
            _add_plan(session, f"expired-{index}", deadline=now - 1)
        _add_plan(session, "future", deadline=now + 60_000)
        _add_plan(session, "already-ended", status=PlanStatus.ENDED, deadline=now - 1)
        _add_plan(session, "removed", status=PlanStatus.REMOVED, deadline=now - 1)
        session.commit()

    with _session(client) as session:
        result = expire_plans(
            session,
            config=SchedulerConfig(expire_batch_size=2, expire_max_rounds=2),
            now=now,
        )
        assert result == {"scanned": 4, "ended": 4, "rounds": 2, "truncated": False}
        statuses = {plan.id: plan.status for plan in session.query(Plan).all()}
        assert statuses["expired-0"] == PlanStatus.ENDED
        assert statuses["expired-1"] == PlanStatus.ENDED
        assert statuses["expired-2"] == PlanStatus.ENDED
        assert statuses["expired-3"] == PlanStatus.ENDED
        assert statuses["expired-4"] == PlanStatus.ONGOING
        assert statuses["future"] == PlanStatus.ONGOING
        assert statuses["already-ended"] == PlanStatus.ENDED
        assert statuses["removed"] == PlanStatus.REMOVED

    with _session(client) as session:
        second = expire_plans(session, config=SchedulerConfig(expire_batch_size=2, expire_max_rounds=5), now=now)
        assert second == {"scanned": 1, "ended": 1, "rounds": 1, "truncated": False}
        third = expire_plans(session, config=SchedulerConfig(expire_batch_size=2, expire_max_rounds=5), now=now)
        assert third == {"scanned": 0, "ended": 0, "rounds": 0, "truncated": False}


def test_reconcile_repairs_only_drift_skips_removed_and_preserves_option_votes(client):
    with _session(client) as session:
        drifted = _add_plan(session, "p1", vote_agree=9, vote_disagree=8, comment_count=7)
        clean = _add_plan(session, "p2", vote_agree=1, vote_disagree=0, comment_count=1, updated_at=123)
        _add_plan(session, "p3", status=PlanStatus.REMOVED, vote_agree=9)
        session.add(Vote(id="v1", plan_id="p1", open_id="u1", type=1, created_at=1, updated_at=1))
        session.add(Vote(id="v2", plan_id="p2", open_id="u2", type=1, created_at=1, updated_at=1))
        session.add(Comment(id="c1", plan_id="p1", open_id="u1", content="x", seq=1, status=CommentStatus.NORMAL, created_at=1))
        session.add(Comment(id="c2", plan_id="p2", open_id="u2", content="x", seq=1, status=CommentStatus.NORMAL, created_at=1))
        session.add(Comment(id="c3", plan_id="p1", open_id="u3", content="deleted", seq=2, status=CommentStatus.REMOVED, created_at=1))
        session.add(OptionVote(plan_id="p1", option_id="a", count=7))
        session.commit()

    with _session(client) as session:
        result = reconcile_counts(session, config=SchedulerConfig(reconcile_batch_size=2))
        assert result["scanned"] == 2
        assert result["fixed"] == 1
        assert result["truncated"] is False
        # p3 is REMOVED so only p1/p2 are listable; batch_size=2 is an exact full batch,
        # so nextCursor is the last processed anchor, matching source
        # cloudfunctions/scheduler/src/handlers/reconcileCounts.ts:100-109
        # (a non-truncated final batch keeps the last anchor as a diagnostic cursor).
        assert result["nextCursor"] == "p2"
        p1 = session.get(Plan, "p1")
        p2 = session.get(Plan, "p2")
        p3 = session.get(Plan, "p3")
        assert (p1.vote_agree, p1.vote_disagree, p1.comment_count) == (1, 0, 1)
        assert (p2.vote_agree, p2.vote_disagree, p2.comment_count) == (1, 0, 1)
        assert p2.updated_at == 123
        assert p3.vote_agree == 9
        assert session.get(OptionVote, ("p1", "a")).count == 7
        assert session.get(Counter, "reconcile:cursor").marker == ""


def test_reconcile_next_cursor_matches_source_when_truncated_mid_batch(client, monkeypatch):
    with _session(client) as session:
        _add_plan(session, "p1")
        _add_plan(session, "p2")
        session.add(Counter(id="reconcile:cursor", value=0, marker="", updated_at=0))
        session.commit()

    ticks = iter((0, 3_000))

    def fake_monotonic_ms() -> int:
        return next(ticks)

    monkeypatch.setattr("app.scheduler.jobs.monotonic_ms", fake_monotonic_ms)
    with _session(client) as session:
        result = reconcile_counts(
            session,
            config=SchedulerConfig(time_budget_ms=2_200, reconcile_batch_size=2),
            started_at=0,
        )
        assert result["truncated"] is True
        # Source returns the last processed anchor when truncated; the persisted
        # marker is also this value so the next run resumes after p1.
        assert result["nextCursor"] == "p1"
        assert session.get(Counter, "reconcile:cursor").marker == "p1"


def test_reconcile_next_cursor_matches_source_after_exact_batch(client):
    with _session(client) as session:
        _add_plan(session, "p1")
        _add_plan(session, "p2")
        session.commit()

    with _session(client) as session:
        result = reconcile_counts(session, config=SchedulerConfig(reconcile_batch_size=2))
        assert result["truncated"] is False
        # The source resets the persisted marker but returns the last anchor in
        # its diagnostic nextCursor when the final query was an exact full batch.
        assert result["nextCursor"] == "p2"
        assert session.get(Counter, "reconcile:cursor").marker == ""


def test_mysql_schema_static_contract_is_complete():
    sql = (Path(__file__).resolve().parents[1] / "schema.sql").read_text(encoding="utf-8")
    assert "SET NAMES utf8mb4;" in sql
    assert sql.count("DEFAULT CHARSET=utf8mb4") == 7
    assert "`stats` JSON NOT NULL" in sql
    assert "`blocks` JSON NOT NULL" in sql
    assert "`options` JSON NOT NULL" in sql
    assert "`types` JSON NOT NULL" in sql
    assert "UNIQUE KEY `uq_votes_plan_open` (`plan_id`, `open_id`)" in sql
    assert "UNIQUE KEY `uq_participations_open_plan` (`open_id`, `plan_id`)" in sql
    assert "PRIMARY KEY (`plan_id`, `option_id`)" in sql
