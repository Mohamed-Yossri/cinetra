"""Bound subprocess lifetime even when Chromium detaches into another process group."""

import subprocess
from pathlib import Path
import psutil


def run_logged(args, *, cwd, env, log: Path, timeout):
    with log.open("w") as stream:
        p = subprocess.Popen(
            args,
            cwd=cwd,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            p.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                children = psutil.Process(p.pid).children(recursive=True)
            except psutil.NoSuchProcess:
                children = []
            for child in reversed(children):
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            p.kill()
            p.wait(timeout=5)
            psutil.wait_procs(children, timeout=3)
            raise RuntimeError(
                f"Render exceeded its lifetime or was interrupted (limit {timeout}s)"
            )
    if p.returncode:
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 6000))
            tail = stream.read().decode(errors="replace")
        raise RuntimeError(tail)
