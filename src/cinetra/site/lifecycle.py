"""Serialize the local SQLite job lifecycle across web threads and the worker."""

import fcntl
from contextlib import contextmanager
from functools import wraps

from django.conf import settings


@contextmanager
def job_mutation_lock():
    # Every read/check/write transition shares this lock. A transaction alone
    # does not make stale application-level reads safe with SQLite.
    with (settings.DATA_DIR / "approval.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def serialized_job_mutation(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        with job_mutation_lock():
            return view(*args, **kwargs)
    return wrapped


@contextmanager
def tutor_request_lock(job_id):
    """One answer per conversation at a time, without blocking other projects."""
    directory = settings.DATA_DIR / "tutor_locks"
    directory.mkdir(exist_ok=True)
    with (directory / f"{job_id}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
