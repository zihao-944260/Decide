from __future__ import annotations

import time

from app.router import ACTIONS
from conftest import call, create_plan, plan_payload


def test_all_thirteen_actions_registered():
    assert len(ACTIONS) == 13
    assert {key for key in ACTIONS} == {
        ("user", "login"),
        ("user", "updateProfile"),
        ("user", "stats"),
        ("plan", "create"),
        ("plan", "update"),
        ("plan", "remove"),
        ("plan", "detail"),
        ("plan", "list"),
        ("plan", "myList"),
        ("vote", "submit"),
        ("comment", "create"),
        ("comment", "list"),
        ("comment", "remove"),
    }


def test_envelope_auth_and_user_contract(client):
    unauthorized = call(client, "user", "stats", open_id=None).json()
    assert unauthorized == {
        "code": 1002,
        "message": "登录状态已失效，请重新进入小程序",
        "data": None,
        "serverTime": unauthorized["serverTime"],
    }
    assert isinstance(unauthorized["serverTime"], int) and unauthorized["serverTime"] > 0

    login = call(
        client,
        "user",
        "login",
        {"nickName": "小明", "avatarUrl": "https://example.com/a.png", "openId": "forged"},
        "alice",
    ).json()
    assert login["code"] == 0 and login["message"] == "ok"
    assert login["data"]["isNew"] is True
    assert login["data"]["userInfo"]["openId"] == "alice"
    assert login["data"]["userInfo"]["stats"] == {"created": 0, "joined": 0, "ongoing": 0}

    stats = call(client, "user", "stats").json()
    assert stats["data"] == {"created": 0, "joined": 0, "ongoing": 0}

    invalid = call(client, "user", "updateProfile", {"nickName": " ", "avatarUrl": "https://x"}).json()
    assert invalid["code"] == 1001
    updated = call(
        client, "user", "updateProfile", {"nickName": "小明", "avatarUrl": "https://example.com/a.png"}
    ).json()
    assert updated["code"] == 0
    assert updated["data"]["userInfo"]["nickName"] == "小明"


def test_plan_lifecycle_and_permissions(client):
    plan_id = create_plan(client)
    detail = call(client, "plan", "detail", {"planId": plan_id}, "bob").json()
    assert detail["code"] == 0
    assert detail["data"]["planId"] == plan_id
    assert detail["data"]["status"] == 1
    assert detail["data"]["blocks"][0]["text"] == "正文"

    listed = call(client, "plan", "list", {}, "bob").json()
    assert listed["data"]["list"][0]["planId"] == plan_id

    # "bob" never logged in → no user document. plan.update resolves user-writability
    # before authorship (source cloudfunctions/plan/src/handlers/update.ts:30 runs
    # Promise.all([getLivePlan, requireWritableUser]) then assertAuthor), so a missing
    # user doc is 1002 even for a non-author — same as test_independent_contract.
    forbidden_update = call(
        client, "plan", "update", {"planId": plan_id, **plan_payload(title="越权")}, "bob"
    ).json()
    assert forbidden_update["code"] == 1002

    updated = call(
        client, "plan", "update", {"planId": plan_id, **plan_payload(title="新标题")}, "author"
    ).json()
    assert updated["data"] == {"ok": True}

    forbidden_remove = call(client, "plan", "remove", {"planId": plan_id}, "bob").json()
    assert forbidden_remove["code"] == 2001
    assert call(client, "plan", "remove", {"planId": plan_id}, "author").json()["data"] == {"ok": True}
    assert call(client, "plan", "detail", {"planId": plan_id}, "author").json()["code"] == 3001
    assert call(client, "plan", "remove", {"planId": plan_id}, "author").json()["code"] == 3001


def test_plan_validation_uses_code_points_and_option_rules(client):
    assert call(client, "user", "login", {}, "author").json()["code"] == 0
    too_long = call(client, "plan", "create", plan_payload(title="😀" * 41), "author").json()
    assert too_long["code"] == 1001 and "不能超过 40 字" in too_long["message"]
    accepted = call(client, "plan", "create", plan_payload(title="😀" * 40), "author").json()
    assert accepted["code"] == 0

    one_option = call(
        client,
        "plan",
        "create",
        plan_payload(optionsEnabled=True, options=[{"id": "a", "name": "甲", "image": "", "order": 0}]),
        "author",
    ).json()
    assert one_option["code"] == 1001 and "至少需要 2 个选项" in one_option["message"]

    duplicate = call(
        client,
        "plan",
        "create",
        plan_payload(
            optionsEnabled=True,
            options=[
                {"id": "a", "name": "甲", "image": "", "order": 0},
                {"id": "a", "name": "乙", "image": "", "order": 1},
            ],
        ),
        "author",
    ).json()
    assert duplicate["code"] == 3003


def test_simple_vote_is_idempotent_and_returns_authoritative_counts(client):
    plan_id = create_plan(client)
    assert call(client, "vote", "submit", {"planId": plan_id, "type": "1"}, "voter").json()["code"] == 1001
    first = call(client, "vote", "submit", {"planId": plan_id, "type": 1}, "voter").json()
    assert first["code"] == 0
    assert first["data"] == {
        "votes": {"agree": 1, "disagree": 0},
        "myVote": 1,
        "options": [],
        "myOption": "",
    }
    duplicate = call(client, "vote", "submit", {"planId": plan_id, "type": 2}, "voter").json()
    assert duplicate["code"] == 3003
    assert duplicate["data"]["votes"] == {"agree": 1, "disagree": 0}
    assert duplicate["data"]["myVote"] == 1
    assert call(client, "vote", "submit", {"planId": plan_id, "type": 1}, "author").json()["code"] == 2001


def test_option_vote_counts_and_closed_plan(client):
    plan_id = create_plan(
        client,
        optionsEnabled=True,
        options=[
            {"id": "a", "name": "甲", "image": "", "order": 0, "count": 999},
            {"id": "b", "name": "乙", "image": "", "order": 1, "count": 999},
        ],
    )
    voted = call(client, "vote", "submit", {"planId": plan_id, "optionId": "a", "type": 999}, "voter").json()
    assert voted["code"] == 0
    assert voted["data"]["myVote"] == 0 and voted["data"]["myOption"] == "a"
    assert [option["count"] for option in voted["data"]["options"]] == [1, 0]
    duplicate = call(client, "vote", "submit", {"planId": plan_id, "optionId": "b"}, "voter").json()
    assert duplicate["code"] == 3003
    assert duplicate["data"]["myOption"] == "a"
    assert call(client, "vote", "submit", {"planId": plan_id, "optionId": "missing"}, "other").json()["code"] == 1001

    closed_id = create_plan(client, title="closed")
    with client.app.state.database.session() as session:
        from app.db.models import Plan

        plan = session.get(Plan, closed_id)
        plan.deadline = int(time.time() * 1000) - 1
        session.commit()
    closed = call(client, "vote", "submit", {"planId": closed_id, "type": 1}, "voter2").json()
    assert closed["code"] == 3002
    assert call(client, "vote", "submit", {"planId": "missing", "type": 1}, "voter2").json()["code"] == 3001


def test_comment_contract_soft_delete_and_missing_user(client):
    plan_id = create_plan(client)
    content = "😀" * 500
    created = call(client, "comment", "create", {"planId": plan_id, "content": content}, "commenter").json()
    assert created["code"] == 0
    comment = created["data"]["comment"]
    assert comment["seq"] == 1 and comment["content"] == content
    assert comment["author"]["openId"] == "commenter"

    too_long = call(client, "comment", "create", {"planId": plan_id, "content": "😀" * 501}, "commenter").json()
    assert too_long["code"] == 1001

    forbidden = call(client, "comment", "remove", {"commentId": comment["commentId"]}, "stranger").json()
    assert forbidden["code"] == 2001
    removed = call(client, "comment", "remove", {"commentId": comment["commentId"]}, "author").json()
    assert removed["data"] == {"ok": True}
    listed = call(client, "comment", "list", {"planId": plan_id}, "stranger").json()
    assert listed["data"]["list"][0]["content"] == ""
    assert listed["data"]["list"][0]["status"] == 1
    assert call(client, "comment", "remove", {"commentId": comment["commentId"]}, "author").json()["code"] == 3003

    ghost = call(client, "comment", "create", {"planId": plan_id, "content": "未建档也可评论"}, "ghost").json()
    assert ghost["code"] == 0
    assert ghost["data"]["comment"]["author"]["nickName"] == "点子商量局用户"


def test_pagination_matches_source_nonempty_last_cursor(client):
    ids = [create_plan(client, title=f"计划{i}") for i in range(3)]
    first = call(client, "plan", "list", {"pageSize": "1"}, "viewer").json()["data"]
    assert first["hasMore"] is True and first["nextCursor"]
    second = call(client, "plan", "list", {"pageSize": 1, "cursor": first["nextCursor"]}, "viewer").json()["data"]
    assert second["hasMore"] is True
    third = call(client, "plan", "list", {"pageSize": 1, "cursor": second["nextCursor"]}, "viewer").json()["data"]
    assert third["hasMore"] is False
    assert third["nextCursor"]
    empty = call(client, "plan", "list", {"pageSize": 1, "cursor": third["nextCursor"]}, "viewer").json()["data"]
    assert empty == {"list": [], "nextCursor": "", "hasMore": False}
    assert len({first["list"][0]["planId"], second["list"][0]["planId"], third["list"][0]["planId"]}) == 3
    assert set(ids) == {first["list"][0]["planId"], second["list"][0]["planId"], third["list"][0]["planId"]}

    invalid = call(client, "plan", "list", {"cursor": "not-a-cursor"}, "viewer").json()
    assert invalid["code"] == 1001


def test_joined_list_and_stats_include_vote_and_comment(client):
    plan_id = create_plan(client)
    assert call(client, "vote", "submit", {"planId": plan_id, "type": 1}, "voter").json()["code"] == 0
    assert call(client, "comment", "create", {"planId": plan_id, "content": "参与"}, "commenter").json()["code"] == 0
    for open_id in ("voter", "commenter"):
        joined = call(client, "plan", "myList", {"filter": "joined"}, open_id).json()["data"]
        assert [row["planId"] for row in joined["list"]] == [plan_id]
        assert call(client, "user", "stats", {}, open_id).json()["data"]["joined"] == 1


def test_rate_limit_sixth_write_returns_4001(client):
    for _ in range(5):
        assert call(client, "user", "login", {}, "limited").json()["code"] == 0
    sixth = call(client, "user", "login", {}, "limited").json()
    assert sixth["code"] == 4001
    assert sixth["message"] == "操作太频繁，请稍后再试"


def test_unknown_action_and_unhandled_error_envelopes(client, monkeypatch):
    missing = call(client, "plan", "doesNotExist", {}, "alice").json()
    assert missing["code"] == 3001

    from app.router import ACTIONS, ActionSpec
    from app.schemas import UserStatsPayload

    def explode(_session, _payload, _ctx):
        raise RuntimeError("smoke failure")

    monkeypatch.setitem(ACTIONS, ("user", "stats"), ActionSpec("read", UserStatsPayload, explode))
    failed = call(client, "user", "stats", {}, "alice").json()
    assert failed == {
        "code": 5000,
        "message": "服务开小差了，请稍后重试",
        "data": None,
        "serverTime": failed["serverTime"],
    }
