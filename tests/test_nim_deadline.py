from types import SimpleNamespace

import pytest

from cinetra.nim import NIMClient, ModelLimiter


def test_expired_planning_budget_never_sends_a_request(monkeypatch):
    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    client = NIMClient(max_calls=3, timeout=15, max_elapsed=0)
    monkeypatch.setattr(client.client.chat.completions, "create",
                        lambda **kwargs: pytest.fail("Expired budget reached provider"))
    with pytest.raises(RuntimeError, match="time budget"):
        client.complete("Test")


def test_remaining_budget_caps_provider_timeout(monkeypatch):
    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=1, timeout=15, max_elapsed=3)
    seen = []

    def options(**kwargs):
        seen.append(kwargs["timeout"])
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content="Planned"))]))))

    monkeypatch.setattr(client.client, "with_options", options)
    assert client.complete("Test") == "Planned"
    assert 0 < seen[0] <= 3
    assert client.calls == 1
