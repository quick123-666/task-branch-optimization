"""定时任务存储与调度（interval / cron / webhook 触发）"""

from __future__ import annotations

import asyncio
import json
import secrets
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .models import generate_id

try:
    from croniter import croniter
except ImportError:
    croniter = None  # type: ignore


VALID_ACTIONS = ("branch_chat", "evaluate_branch", "run_tool")
SCHEDULE_INTERVAL = "interval"
SCHEDULE_CRON = "cron"
SCHEDULE_WEBHOOK = "webhook"


@dataclass
class ScheduledJob:
    id: str
    name: str
    action: str
    payload: Dict[str, Any]
    interval_seconds: int
    enabled: bool = True
    last_run_at: Optional[float] = None
    next_run_at: Optional[float] = None
    last_status: Optional[str] = None
    last_result: Optional[str] = None
    last_error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    schedule_type: str = SCHEDULE_INTERVAL
    cron_expr: Optional[str] = None
    webhook_token: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "action": self.action,
            "payload": self.payload,
            "interval_seconds": self.interval_seconds,
            "enabled": self.enabled,
            "last_run_at": self.last_run_at,
            "next_run_at": self.next_run_at,
            "last_status": self.last_status,
            "last_result": self.last_result,
            "last_error": self.last_error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "schedule_type": self.schedule_type,
            "cron_expr": self.cron_expr,
            "webhook_token": self.webhook_token,
            "webhook_url": (
                f"/api/webhooks/jobs/{self.webhook_token}" if self.webhook_token else None
            ),
        }


def compute_next_run(job: ScheduledJob, *, from_time: Optional[float] = None) -> Optional[float]:
    """计算下次运行时间；webhook 纯触发型返回 None"""
    now = from_time or time.time()
    st = job.schedule_type or SCHEDULE_INTERVAL

    if st == SCHEDULE_WEBHOOK:
        return None

    if st == SCHEDULE_CRON and job.cron_expr:
        if croniter is None:
            return now + max(60, job.interval_seconds)
        try:
            itr = croniter(job.cron_expr, now)
            return float(itr.get_next())
        except Exception:
            return now + max(60, job.interval_seconds)

    return now + max(60, int(job.interval_seconds))


class ScheduledJobStorage:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS scheduled_jobs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                action TEXT NOT NULL,
                payload TEXT NOT NULL,
                interval_seconds INTEGER NOT NULL,
                enabled INTEGER DEFAULT 1,
                last_run_at REAL,
                next_run_at REAL,
                last_status TEXT,
                last_result TEXT,
                last_error TEXT,
                created_at REAL,
                updated_at REAL
            )
            """
        )
        cols = {r[1] for r in cursor.execute("PRAGMA table_info(scheduled_jobs)").fetchall()}
        for col, ddl in (
            ("schedule_type", "TEXT DEFAULT 'interval'"),
            ("cron_expr", "TEXT"),
            ("webhook_token", "TEXT"),
        ):
            if col not in cols:
                cursor.execute(f"ALTER TABLE scheduled_jobs ADD COLUMN {col} {ddl}")
        conn.commit()
        conn.close()

    def _row_to_job(self, row) -> ScheduledJob:
        base = ScheduledJob(
            id=row[0],
            name=row[1],
            action=row[2],
            payload=json.loads(row[3] or "{}"),
            interval_seconds=int(row[4]),
            enabled=bool(row[5]),
            last_run_at=row[6],
            next_run_at=row[7],
            last_status=row[8],
            last_result=row[9],
            last_error=row[10],
            created_at=row[11],
            updated_at=row[12],
        )
        if len(row) >= 16:
            base.schedule_type = row[13] or SCHEDULE_INTERVAL
            base.cron_expr = row[14]
            base.webhook_token = row[15]
        return base

    def create(
        self,
        name: str,
        action: str,
        payload: Dict[str, Any],
        interval_seconds: int,
        *,
        enabled: bool = True,
        run_immediately: bool = False,
        schedule_type: str = SCHEDULE_INTERVAL,
        cron_expr: Optional[str] = None,
        webhook_token: Optional[str] = None,
    ) -> ScheduledJob:
        if action not in VALID_ACTIONS:
            raise ValueError(f"不支持的动作: {action}")

        schedule_type = schedule_type or SCHEDULE_INTERVAL
        if schedule_type not in (SCHEDULE_INTERVAL, SCHEDULE_CRON, SCHEDULE_WEBHOOK):
            raise ValueError(f"不支持的 schedule_type: {schedule_type}")

        if schedule_type == SCHEDULE_CRON:
            if not cron_expr:
                raise ValueError("cron 调度需要 cron_expr")
            if croniter is None:
                raise ValueError("请安装 croniter: pip install croniter")
            if not croniter.is_valid(cron_expr):
                raise ValueError(f"无效的 cron 表达式: {cron_expr}")

        interval_seconds = max(60, int(interval_seconds))
        now = time.time()
        job_id = generate_id("sched")
        token = webhook_token
        if schedule_type == SCHEDULE_WEBHOOK and not token:
            token = secrets.token_urlsafe(24)

        draft = ScheduledJob(
            id=job_id,
            name=name.strip(),
            action=action,
            payload=payload,
            interval_seconds=interval_seconds,
            enabled=enabled,
            schedule_type=schedule_type,
            cron_expr=cron_expr,
            webhook_token=token,
        )
        if schedule_type == SCHEDULE_WEBHOOK:
            next_run = None
        elif run_immediately:
            next_run = now
        else:
            next_run = compute_next_run(draft, from_time=now)

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO scheduled_jobs
            (id, name, action, payload, interval_seconds, enabled, next_run_at,
             created_at, updated_at, schedule_type, cron_expr, webhook_token)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                name.strip(),
                action,
                json.dumps(payload, ensure_ascii=False),
                interval_seconds,
                1 if enabled else 0,
                next_run,
                now,
                now,
                schedule_type,
                cron_expr,
                token,
            ),
        )
        conn.commit()
        conn.close()
        return self.get(job_id)  # type: ignore

    def get(self, job_id: str) -> Optional[ScheduledJob]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scheduled_jobs WHERE id = ?", (job_id,))
        row = cursor.fetchone()
        conn.close()
        return self._row_to_job(row) if row else None

    def get_by_webhook_token(self, token: str) -> Optional[ScheduledJob]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM scheduled_jobs WHERE webhook_token = ? AND enabled = 1",
            (token,),
        )
        row = cursor.fetchone()
        conn.close()
        return self._row_to_job(row) if row else None

    def list_jobs(self) -> List[ScheduledJob]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scheduled_jobs ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()
        return [self._row_to_job(r) for r in rows]

    def list_due(self, now: Optional[float] = None) -> List[ScheduledJob]:
        now = now or time.time()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM scheduled_jobs
            WHERE enabled = 1
              AND schedule_type != ?
              AND next_run_at IS NOT NULL
              AND next_run_at <= ?
            ORDER BY next_run_at ASC
            """,
            (SCHEDULE_WEBHOOK, now),
        )
        rows = cursor.fetchall()
        conn.close()
        return [self._row_to_job(r) for r in rows]

    def set_enabled(self, job_id: str, enabled: bool) -> Optional[ScheduledJob]:
        job = self.get(job_id)
        if not job:
            return None
        now = time.time()
        next_run = job.next_run_at
        if enabled:
            if job.schedule_type == SCHEDULE_WEBHOOK:
                next_run = None
            elif next_run is None or next_run < now:
                next_run = compute_next_run(job, from_time=now)

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE scheduled_jobs
            SET enabled = ?, next_run_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (1 if enabled else 0, next_run, now, job_id),
        )
        conn.commit()
        conn.close()
        return self.get(job_id)

    def delete(self, job_id: str) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM scheduled_jobs WHERE id = ?", (job_id,))
        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return deleted

    def mark_running(self, job_id: str) -> None:
        now = time.time()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE scheduled_jobs SET last_status = ?, updated_at = ? WHERE id = ?",
            ("running", now, job_id),
        )
        conn.commit()
        conn.close()

    def mark_result(
        self,
        job_id: str,
        *,
        ok: bool,
        result: str = "",
        error: str = "",
        job: Optional[ScheduledJob] = None,
    ) -> None:
        now = time.time()
        job = job or self.get(job_id)
        next_run = compute_next_run(job, from_time=now) if job else None

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE scheduled_jobs SET
                last_run_at = ?,
                next_run_at = ?,
                last_status = ?,
                last_result = ?,
                last_error = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                now,
                next_run,
                "ok" if ok else "error",
                result[:4000] if result else None,
                error[:2000] if error else None,
                now,
                job_id,
            ),
        )
        conn.commit()
        conn.close()


JobExecutor = Callable[["ScheduledJob"], Any]


class ScheduledTaskRunner:
    """后台轮询并执行到期定时任务"""

    def __init__(
        self,
        storage: ScheduledJobStorage,
        executor: JobExecutor,
        tick_seconds: int = 15,
    ):
        self.storage = storage
        self.executor = executor
        self.tick_seconds = max(5, tick_seconds)
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._running_jobs: set[str] = set()

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())
        print(f"[Scheduler] 定时任务调度器已启动（tick={self.tick_seconds}s）")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def run_now(self, job_id: str) -> Dict[str, Any]:
        job = self.storage.get(job_id)
        if not job:
            return {"ok": False, "error": "任务不存在"}
        if job.id in self._running_jobs:
            return {"ok": False, "error": "任务正在执行中"}
        return await self._execute(job, manual=True)

    async def trigger_webhook(self, token: str) -> Dict[str, Any]:
        job = self.storage.get_by_webhook_token(token)
        if not job:
            return {"ok": False, "error": "无效或未启用的 webhook token"}
        if job.id in self._running_jobs:
            return {"ok": False, "error": "任务正在执行中"}
        return await self._execute(job, manual=True)

    async def _loop(self) -> None:
        while self._running:
            try:
                due = self.storage.list_due()
                for job in due:
                    if job.id in self._running_jobs:
                        continue
                    asyncio.create_task(self._execute(job))
            except Exception as exc:
                print(f"[Scheduler] 轮询异常: {exc}")
            await asyncio.sleep(self.tick_seconds)

    async def _execute(self, job: ScheduledJob, manual: bool = False) -> Dict[str, Any]:
        self._running_jobs.add(job.id)
        self.storage.mark_running(job.id)
        try:
            result = await self.executor(job)
            summary = str(result.get("summary", result))[:4000]
            self.storage.mark_result(
                job.id,
                ok=True,
                result=summary,
                job=job,
            )
            if manual:
                job = self.storage.get(job.id)
            return {"ok": True, "job_id": job.id, "result": result}
        except Exception as exc:
            self.storage.mark_result(
                job.id,
                ok=False,
                error=str(exc),
                job=job,
            )
            return {"ok": False, "job_id": job.id, "error": str(exc)}
        finally:
            self._running_jobs.discard(job.id)
