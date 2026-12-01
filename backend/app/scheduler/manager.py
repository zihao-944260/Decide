from __future__ import annotations

import time
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..config import Settings
from ..db.session import Database
from ..timeutil import now_ms
from .jobs import SchedulerConfig, expire_plans, reconcile_counts


class SchedulerManager:
    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.settings = settings
        self.config = SchedulerConfig(
            time_budget_ms=settings.scheduler_time_budget_ms,
            expire_batch_size=settings.expire_batch_size,
            expire_max_rounds=settings.expire_max_rounds,
            reconcile_batch_size=settings.reconcile_batch_size,
        )
        self.scheduler = BackgroundScheduler(timezone=ZoneInfo(settings.scheduler_timezone))

    def _expire(self) -> None:
        with self.database.session() as session:
            expire_plans(session, config=self.config, now=now_ms())

    def _reconcile(self) -> None:
        with self.database.session() as session:
            reconcile_counts(session, config=self.config)

    def register(self) -> None:
        self.scheduler.add_job(
            self._expire,
            CronTrigger(second="0", timezone=ZoneInfo(self.settings.scheduler_timezone)),
            id="expirePlans",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
        self.scheduler.add_job(
            self._reconcile,
            CronTrigger(hour=4, minute=0, second=0, timezone=ZoneInfo(self.settings.scheduler_timezone)),
            id="reconcileCounts",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )

    def start(self) -> None:
        if not self.settings.scheduler_enabled:
            return
        self.register()
        self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def run_manual(self, job: str) -> dict:
        started = time.monotonic()
        try:
            if job in {"expire", "expirePlans"}:
                with self.database.session() as session:
                    summary = expire_plans(session, config=self.config, now=now_ms())
                canonical = "expire"
            elif job in {"reconcile", "reconcileCounts"}:
                with self.database.session() as session:
                    summary = reconcile_counts(session, config=self.config)
                canonical = "reconcile"
            else:
                return {"ok": False, "job": job, "error": "unsupported scheduler job", "elapsedMs": 0}
            return {"ok": True, "job": canonical, **summary, "elapsedMs": int((time.monotonic() - started) * 1000)}
        except Exception as exc:
            return {"ok": False, "job": job, "error": f"{type(exc).__name__}: {exc}", "elapsedMs": int((time.monotonic() - started) * 1000)}
