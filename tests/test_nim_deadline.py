from types import SimpleNamespace

import pytest

from cinetra.nim import NIMClient, NIMError, ModelLimiter


def test_persistent_budget_hook_runs_before_http_and_can_prevent_it(monkeypatch):
    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    def exhausted():
        raise RuntimeError("Persistent quota exhausted")
    client = NIMClient(before_request=exhausted)
    monkeypatch.setattr(client.client.chat.completions, "create",
                        lambda **kwargs: pytest.fail("Unreserved request reached the provider"))
    with pytest.raises(RuntimeError, match="Persistent quota"):
        client.complete("Draft")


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


@pytest.mark.parametrize("planning,vision,model,expect_control", [
    (True, False, "nvidia/nemotron-3-super-120b-a12b", True),
    (False, False, "nvidia/nemotron-3-super-120b-a12b", False),
    (True, True, "nvidia/nemotron-3-super-120b-a12b", False),
    (True, False, "another/provider-model", False),
])
def test_web_planning_selects_fast_answer_only_for_supported_model(
    monkeypatch, planning, vision, model, expect_control,
):
    from cinetra import nim

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(nim, "CODEGEN_MODEL", model)
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=1, planning=planning)
    requests = []

    def create(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop", message=SimpleNamespace(content='{"script":"A draft"}'),
        )])

    monkeypatch.setattr(client.client.chat.completions, "create", create)
    assert client.complete("Draft an explainer", vision=vision).startswith('{"script"')
    if expect_control:
        assert requests[0]["extra_body"]["chat_template_kwargs"]["enable_thinking"] is False
    else:
        assert "extra_body" not in requests[0]


def test_reference_lookup_does_not_spend_model_deadline(monkeypatch):
    from cinetra import nim

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    now = [100.0]
    monkeypatch.setattr(nim.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=2, timeout=30, max_elapsed=45, planning=True)
    now[0] += 60  # Slow unrelated work between construction and the first call.
    seen = []

    def options(**kwargs):
        seen.append(kwargs["timeout"])
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(content="Planned"))]))))

    monkeypatch.setattr(client.client, "with_options", options)
    assert client.complete("First") == "Planned"
    now[0] += 40
    assert client.complete("Second") == "Planned"
    assert seen == [30, 5]  # The second call shares, rather than resets, the budget.


@pytest.mark.parametrize("finish,content,category", [
    ("length", '{"script":"an unfinished', "incomplete"),
    ("length", None, "incomplete"),
    ("stop", None, "empty"),
    ("stop", "  ", "empty"),
])
def test_reasoning_only_or_truncated_output_is_not_a_script(monkeypatch, finish, content, category):
    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=3, planning=True)
    monkeypatch.setattr(client.client.chat.completions, "create", lambda **kwargs:
        SimpleNamespace(choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(
            content=content, reasoning_content="Private reasoning is not narration"))]))
    with pytest.raises(NIMError) as failure:
        client.complete("Draft an explainer")
    assert failure.value.category == category
    assert client.calls == 1
    assert "Private reasoning" not in str(failure.value)


def test_one_attempt_timeout_keeps_its_cause_instead_of_budget_error(monkeypatch):
    import httpx
    from openai import APITimeoutError

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=1, planning=True)

    def timeout(**kwargs):
        raise APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))

    monkeypatch.setattr(client.client.chat.completions, "create", timeout)
    with pytest.raises(NIMError) as failure:
        client.complete("Draft")
    assert failure.value.category == "timeout"
    assert client.calls == 1


@pytest.mark.parametrize("status,category", [(401, "authentication"), (403, "authentication"),
                                            (429, "rate_limit"), (503, "unavailable")])
def test_provider_error_classification_never_exposes_response_body(monkeypatch, status, category):
    import httpx
    from openai import APIStatusError

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(ModelLimiter, "acquire", lambda self, deadline=None: None)
    client = NIMClient(max_calls=1, planning=True)

    def reject(**kwargs):
        response = httpx.Response(status, request=httpx.Request("POST", "https://example.invalid"))
        raise APIStatusError("sensitive-provider-text", response=response, body={"secret": "hidden"})

    monkeypatch.setattr(client.client.chat.completions, "create", reject)
    with pytest.raises(NIMError) as failure:
        client.complete("Draft")
    assert failure.value.category == category
    assert "sensitive-provider-text" not in str(failure.value)
    assert "hidden" not in str(failure.value)
