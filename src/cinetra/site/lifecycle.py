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
