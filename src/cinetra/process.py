"""Bound subprocess lifetime even when Chromium detaches into another process group."""

import os
import signal
import subprocess
import threading
import time
from pathlib import Path
import psutil


def _stop_process(process):
    try:
        children = psutil.Process(process.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    for child in reversed(children):
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass
    if hasattr(os, "killpg"):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)
    psutil.wait_procs(children, timeout=3)


def run_captured(args, *, cwd=None, env=None, timeout=180, output_limit=1024 * 1024):
    """Capture bounded output, killing the process tree on overflow or timeout.

    Generated code controls its stdout. communicate() would let it allocate
    arbitrary amounts of memory in the unsandboxed worker before the timeout.
    """
    process = subprocess.Popen(
        [str(arg) for arg in args], cwd=cwd, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=True,
    )
    exceeded = threading.Event()
    buffers = [bytearray(), bytearray()]

    def collect(stream, buffer):
        try:
            while chunk := stream.read(65536):
                remaining = output_limit - len(buffer)
                buffer.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    exceeded.set()
        finally:
            stream.close()

    readers = [
        threading.Thread(target=collect, args=(stream, buffer), daemon=True)
        for stream, buffer in zip((process.stdout, process.stderr), buffers)
    ]
    for reader in readers:
        reader.start()
    deadline = time.monotonic() + timeout
    try:
        while process.poll() is None:
            if exceeded.is_set():
                raise RuntimeError("Process output exceeded its safety limit")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(args, timeout)
            try:
                process.wait(timeout=min(0.1, remaining))
            except subprocess.TimeoutExpired:
                pass
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        _stop_process(process)
        raise RuntimeError(
            f"Render exceeded its lifetime or was interrupted (limit {timeout}s)"
        ) from exc
    except Exception:
        _stop_process(process)
        raise
    finally:
        for reader in readers:
            reader.join(timeout=3)
    if any(reader.is_alive() for reader in readers):
        _stop_process(process)
        raise RuntimeError("Render left an unfinished output stream")
    if exceeded.is_set():
        raise RuntimeError("Process output exceeded its safety limit")
    return subprocess.CompletedProcess(
        args, process.returncode,
        buffers[0].decode(errors="replace"), buffers[1].decode(errors="replace"),
    )


def run_logged(args, *, cwd, env, log: Path, timeout):
    try:
        result = run_captured(args, cwd=cwd, env=env, timeout=timeout)
    except RuntimeError as exc:
        log.write_text(str(exc), encoding="utf-8")
        raise
    log.write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout)[-6000:])
