"""A small, reliable work queue stored in PostgreSQL.

Tasks are claimed with SELECT ... FOR UPDATE SKIP LOCKED, so any number of
worker processes can run side by side. Failed tasks are retried with backoff.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Task

MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=10)


def enqueue(db: Session, kind: str, payload: dict) -> Task:
    task = Task(kind=kind, payload=payload)
    db.add(task)
    return task


def claim(db: Session) -> Task | None:
    now = datetime.now(timezone.utc)
    # Give back tasks whose worker died mid-way.
    db.execute(
        update(Task)
        .where(Task.status == "running", Task.updated_at < now - STALE_AFTER)
        .values(status="pending")
    )
    task = db.execute(
        select(Task)
        .where(Task.status == "pending", Task.run_after <= now)
        .order_by(Task.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()
    if task is None:
        db.commit()
        return None
    task.status = "running"
    task.attempts += 1
    db.commit()
    return task


def mark_done(db: Session, task: Task) -> None:
    task.status = "done"
    task.last_error = None
    db.commit()


def mark_failed(db: Session, task: Task, error: str) -> bool:
    """Record a failure. Returns True if the task will be retried."""
    task.last_error = error[:2000]
    if task.attempts < MAX_ATTEMPTS:
        task.status = "pending"
        task.run_after = datetime.now(timezone.utc) + timedelta(seconds=10 * 2 ** task.attempts)
        db.commit()
        return True
    task.status = "failed"
    db.commit()
    return False
