"""Background worker. Run with:  python -m app.worker"""
import logging
import signal
import threading
import time

from app.config import get_settings
from app.db import session_factory
from app.services import queue
from app.services.pipeline import HANDLERS, PermanentError

log = logging.getLogger("hirelens.worker")


def run_once() -> bool:
    """Process one task. Returns False when the queue is empty."""
    db = session_factory()()
    try:
        task = queue.claim(db)
        if task is None:
            return False
        handler = HANDLERS.get(task.kind)
        if handler is None:
            queue.mark_failed(db, task, f"unknown task kind {task.kind}")
            return True
        run, on_fail = handler
        final = task.attempts >= queue.MAX_ATTEMPTS
        try:
            run(db, task.payload, final)
            queue.mark_done(db, task)
        except PermanentError as e:
            db.rollback()
            task.attempts = queue.MAX_ATTEMPTS
            queue.mark_failed(db, task, str(e))
            on_fail(db, task.payload, str(e))
        except Exception as e:
            log.exception("Task %s (%s) failed", task.id, task.kind)
            db.rollback()
            if not queue.mark_failed(db, task, str(e)):
                on_fail(db, task.payload, "Processing failed. Please retry.")
        return True
    finally:
        db.close()


def drain(max_tasks: int = 1000) -> int:
    """Process tasks until the queue is empty (used by tests and scripts)."""
    n = 0
    while n < max_tasks and run_once():
        n += 1
    return n


_stop = threading.Event()


def loop() -> None:
    poll = get_settings().worker_poll_seconds
    log.info("Worker started")
    while not _stop.is_set():
        try:
            if not run_once():
                _stop.wait(poll)
        except Exception:
            log.exception("Worker loop error")
            _stop.wait(5)
    log.info("Worker stopped")


def start_in_background() -> threading.Thread:
    t = threading.Thread(target=loop, name="hirelens-worker", daemon=True)
    t.start()
    return t


def stop() -> None:
    _stop.set()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: stop())
    signal.signal(signal.SIGINT, lambda *_: stop())
    loop()
