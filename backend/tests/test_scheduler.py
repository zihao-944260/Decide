from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from conftest import call, create_plan
from app.db.models import Plan
from app.config import Settings
from app.main import create_app
from app.scheduler.jobs import SchedulerConfig, expire_plans, reconcile_counts
from app.scheduler.manager import SchedulerManager
from app.timeutil import monotonic_ms


def test_manual_expire_is_idempotent(client):
    plan_id = create_plan(client)
    with client.app.state.database.session() as session:
        plan = session.get(Plan, plan_id)
        plan.deadline = int(time.time() * 1000) - 1
        session.commit()

    first = client.post("/internal/scheduler/expirePlans", headers={"X-Scheduler-Token": "test-token"}).json()
    assert first["ok"] is True and first["job"] == "expire"
    assert first["scanned"] == 1 and first["ended"] == 1
    second = client.post("/internal/scheduler/expirePlans", headers={"X-Scheduler-Token": "test-token"}).json()
    assert second["ended"] == 0

    with client.app.state.database.session() as session:
        assert session.get(Plan, plan_id).status == 2


def test_reconcile_repairs_drift_and_resets_cursor(client):
    plan_id = create_plan(client)
    with client.app.state.database.session() as session:
        plan = session.get(Plan, plan_id)
        plan.vote_agree = 9
        plan.vote_disagree = 8
        plan.comment_count = 7
        session.commit()

    result = client.post("/internal/scheduler/reconcileCounts", headers={"X-Scheduler-Token": "test-token"}).json()
    assert result["ok"] is True and result["fixed"] == 1
    assert result["nextCursor"] == ""
    with client.app.state.database.session() as session:
        plan = session.get(Plan, plan_id)
        assert (plan.vote_agree, plan.vote_disagree, plan.comment_count) == (0, 0, 0)


def test_scheduler_budget_and_manual_auth(client):
    denied = client.post("/internal/scheduler/expire")
    assert denied.status_code == 401

    with client.app.state.database.session() as session:
        expired = expire_plans(
            session,
            config=SchedulerConfig(time_budget_ms=-1),
            started_at=monotonic_ms(),
            now=int(time.time() * 1000),
        )
        assert expired == {"scanned": 0, "ended": 0, "rounds": 0, "truncated": True}
        reconciled = reconcile_counts(
            session,
            config=SchedulerConfig(time_budget_ms=-1),
            started_at=monotonic_ms(),
        )
        assert reconciled["truncated"] is True
        assert reconciled["nextCursor"] == ""


def test_manual_scheduler_is_fail_closed_when_no_token_configured():
    # fail-closed 默认：未配置 scheduler_token 时，手动端点一律拒绝（401），
    # 不再放行任意调用者触发写库。这里用一个独立 app（scheduler_token=None）验证。
    settings = Settings(
        database_url="sqlite:///:memory:",
        db_auto_create=True,
        db_echo=False,
        auth_mode="header",
        scheduler_enabled=False,
        scheduler_token=None,
    )
    with TestClient(create_app(settings)) as no_token_client:
        denied = no_token_client.post("/internal/scheduler/expirePlans")
        assert denied.status_code == 401
        assert denied.json() == {"ok": False, "error": "scheduler auth not configured"}


def test_scheduler_registers_two_jobs():
    manager = SchedulerManager(None, Settings(scheduler_timezone="Asia/Shanghai"))
    manager.register()
    assert {job.id for job in manager.scheduler.get_jobs()} == {"expirePlans", "reconcileCounts"}
    manager.shutdown()


def test_mysql_schema_contains_required_tables_and_constraints():
    sql = (Path(__file__).resolve().parents[1] / "schema.sql").read_text(encoding="utf-8")
    for table in ("users", "plans", "votes", "comments", "participations", "counters", "option_votes"):
        assert f"CREATE TABLE IF NOT EXISTS `{table}`" in sql
    assert "UNIQUE KEY `uq_votes_plan_open` (`plan_id`, `open_id`)" in sql
    assert "UNIQUE KEY `uq_participations_open_plan` (`open_id`, `plan_id`)" in sql
    assert "DEFAULT CHARSET=utf8mb4" in sql
    assert "`option_votes`" in sql
