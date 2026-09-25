"""Bounded NIM access. No automatic paid-provider failover."""

import base64
import os
import random
import threading
import time
from pathlib import Path
from openai import OpenAI, APIConnectionError, APIStatusError

CODEGEN_MODEL = os.getenv("CINETRA_CODEGEN_MODEL", "nvidia/nemotron-3-super-120b-a12b")
VISION_MODEL = os.getenv("CINETRA_VISION_MODEL", "meta/llama-3.2-11b-vision-instruct")


class ModelLimiter:
    def __init__(self, rpm=40):
        self.interval = 60 / rpm
        self.lock = threading.Lock()
        self.next = 0.0

    def acquire(self, deadline=None):
        with self.lock:
            now = time.monotonic()
            delay = max(0, self.next - now)
            if deadline is not None and now + delay >= deadline:
                raise RuntimeError("Planning time budget exhausted")
            time.sleep(delay)
            self.next = time.monotonic() + self.interval


class NIMClient:
    _limiters = {}
    _lock = threading.Lock()
    _concurrency = threading.BoundedSemaphore(2)

    def __init__(self, max_calls=8, *, timeout=90, max_elapsed=None):
        key = os.getenv("NVIDIA_NIM_API_KEY") or os.getenv("NVIDIA_KEY")
        if not key:
            raise RuntimeError("Set NVIDIA_KEY or NVIDIA_NIM_API_KEY")
        self.client = OpenAI(
            api_key=key,
            base_url=os.getenv(
                "NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"
            ),
            timeout=timeout,
            max_retries=0,
        )
        self.max_calls, self.calls = max_calls, 0
        self.timeout = timeout
        self.deadline = time.monotonic() + max_elapsed if max_elapsed is not None else None
        self.budget_lock = threading.Lock()

    def complete(self, prompt, *, image: Path | None = None, vision=False):
        model = VISION_MODEL if vision else CODEGEN_MODEL
        with self._lock:
            limiter = self._limiters.setdefault(model, ModelLimiter())
        content = [{"type": "text", "text": prompt}]
        if image:
            encoded = base64.b64encode(image.read_bytes()).decode()
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{encoded}"},
                }
            )
        for attempt in range(3):
            with self.budget_lock:
                if self.calls >= self.max_calls:
                    raise RuntimeError(
                        "LLM call budget exhausted; use deterministic fallback"
                    )
                self.calls += 1
            try:
                remaining = self.deadline - time.monotonic() if self.deadline is not None else None
                if remaining is not None and remaining <= 0:
                    raise RuntimeError("Planning time budget exhausted")
                acquired = self._concurrency.acquire(timeout=remaining)
                if not acquired:
                    raise RuntimeError("Planning time budget exhausted")
                try:
                    if self.deadline is None:
                        limiter.acquire()
                        client = self.client
                    else:
                        limiter.acquire(deadline=self.deadline)
                        remaining = self.deadline - time.monotonic()
                        if remaining <= 0:
                            raise RuntimeError("Planning time budget exhausted")
                        client = self.client.with_options(timeout=min(self.timeout, remaining))
                    response = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": content}],
                        temperature=0.2,
                        max_tokens=3500,
                    )
                finally:
                    self._concurrency.release()
                result = response.choices[0].message.content
                if not result:
                    raise RuntimeError("NIM returned empty content")
                return result
            except (APIConnectionError, APIStatusError) as exc:
                status = getattr(exc, "status_code", None)
                if attempt == 2 or (
                    status is not None and status not in (408, 429) and status < 500
                ):
                    raise
                delay = 2**attempt + random.random()
                if self.deadline is not None and time.monotonic() + delay >= self.deadline:
                    raise RuntimeError("Planning time budget exhausted") from None
                time.sleep(delay)
