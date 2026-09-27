"""Bounded NIM access. No automatic paid-provider failover."""

import base64
import os
import random
import threading
import time
from pathlib import Path
from openai import OpenAI, APIConnectionError, APIStatusError, APITimeoutError

CODEGEN_MODEL = os.getenv("CINETRA_CODEGEN_MODEL", "nvidia/nemotron-3-super-120b-a12b")
VISION_MODEL = os.getenv("CINETRA_VISION_MODEL", "meta/llama-3.2-11b-vision-instruct")


class NIMError(RuntimeError):
    """Safe failure categories; never expose provider bodies or credentials."""

    MESSAGES = {
        "timeout": "Planning time budget exhausted or provider request timed out",
        "rate_limit": "The AI provider is currently rate limited",
        "authentication": "The AI provider rejected the configured credentials",
        "unavailable": "The AI provider is unavailable",
        "incomplete": "The AI response ended before it was complete",
        "empty": "The AI provider returned no final answer",
        "budget": "LLM call budget exhausted; use deterministic fallback",
        "not_configured": "Set NVIDIA_KEY or NVIDIA_NIM_API_KEY",
    }

    def __init__(self, category):
        self.category = category if category in self.MESSAGES else "unavailable"
        super().__init__(self.MESSAGES[self.category])


def _provider_failure(exc):
    if isinstance(exc, APITimeoutError) or getattr(exc, "status_code", None) == 408:
        return NIMError("timeout")
    status = getattr(exc, "status_code", None)
    if status == 429:
        return NIMError("rate_limit")
    if status in (401, 403):
        return NIMError("authentication")
    return NIMError("unavailable")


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
                raise NIMError("timeout")
            time.sleep(delay)
            self.next = time.monotonic() + self.interval


class NIMClient:
    _limiters = {}
    _lock = threading.Lock()
    _concurrency = threading.BoundedSemaphore(2)

    def __init__(self, max_calls=8, *, timeout=90, max_elapsed=None, planning=False, max_attempts=3,
                 before_request=None):
        if max_attempts not in (1, 2, 3):
            raise ValueError("Provider attempts must be between one and three")
        key = os.getenv("NVIDIA_NIM_API_KEY") or os.getenv("NVIDIA_KEY")
        if not key:
            raise NIMError("not_configured")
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
        # Reference lookup happens before the first model call. Its latency must
        # not spend the model's separate request budget.
        self.max_elapsed, self.deadline = max_elapsed, None
        self.planning = planning
        self.max_attempts = max_attempts
        self.budget_lock = threading.Lock()
        self.before_request = before_request

    def complete(self, prompt, *, image: Path | None = None, vision=False, max_tokens=3500):
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 3500:
            raise ValueError("Invalid response token budget")
        model = VISION_MODEL if vision else CODEGEN_MODEL
        with self.budget_lock:
            if self.max_elapsed is not None and self.deadline is None:
                self.deadline = time.monotonic() + self.max_elapsed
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
        request_options = {}
        if self.planning and not vision and model.startswith("nvidia/nemotron-3-"):
            # Nemotron 3 defaults to reasoning. With short web time/token budgets,
            # it can time out or consume all tokens without returning script JSON.
            # This documented control applies to this model family only.
            request_options["extra_body"] = {
                "chat_template_kwargs": {"enable_thinking": False}
            }
        for attempt in range(self.max_attempts):
            with self.budget_lock:
                if self.calls >= self.max_calls:
                    raise NIMError("budget")
                self.calls += 1
            if self.before_request:
                self.before_request()
            try:
                remaining = self.deadline - time.monotonic() if self.deadline is not None else None
                if remaining is not None and remaining <= 0:
                    raise NIMError("timeout")
                acquired = self._concurrency.acquire(timeout=remaining)
                if not acquired:
                    raise NIMError("timeout")
                try:
                    if self.deadline is None:
                        limiter.acquire()
                        client = self.client
                    else:
                        limiter.acquire(deadline=self.deadline)
                        remaining = self.deadline - time.monotonic()
                        if remaining <= 0:
                            raise NIMError("timeout")
                        client = self.client.with_options(timeout=min(self.timeout, remaining))
                    response = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": content}],
                        temperature=0.2,
                        max_tokens=max_tokens,
                        **request_options,
                    )
                finally:
                    self._concurrency.release()
                if not response.choices:
                    raise NIMError("empty")
                choice = response.choices[0]
                if getattr(choice, "finish_reason", None) == "length":
                    raise NIMError("incomplete")
                result = choice.message.content
                if not isinstance(result, str) or not result.strip():
                    raise NIMError("empty")
                return result
            except (APIConnectionError, APIStatusError) as exc:
                status = getattr(exc, "status_code", None)
                if attempt == self.max_attempts - 1 or self.calls >= self.max_calls or (
                    status is not None and status not in (408, 429) and status < 500
                ):
                    raise _provider_failure(exc) from None
                delay = 2**attempt + random.random()
                if self.deadline is not None and time.monotonic() + delay >= self.deadline:
                    raise NIMError("timeout") from None
                time.sleep(delay)
