import io
import json
import urllib.error
import urllib.parse
from types import SimpleNamespace

import pytest

from cinetra import research


def page(title="Moon", index=1, **changes):
    result = {
        "pageid": index + 100 if type(index) is int else 100, "ns": 0, "index": index,
        "title": title, "extract": f"{title} is a topic described by this reference.",
        "fullurl": "https://en.wikipedia.org/wiki/" + urllib.parse.quote((title if isinstance(title, str) else "Moon").replace(" ", "_")),
    }
    return result | changes


class FakeResponse(io.BytesIO):
    status = 200

    def __init__(self, payload, *, final_url=research.API_URL, headers=None):
        super().__init__(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
        self.final_url = final_url
        self.headers = headers or {}
        self.read_sizes = []

    def geturl(self):
        return self.final_url

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


def fake_request(monkeypatch, response=None, error=None):
    calls, handlers = [], []

    def open_request(request, *, timeout):
        calls.append((request, timeout))
        if error:
            raise error
        return response

    def build(*supplied):
        handlers.extend(supplied)
        return SimpleNamespace(open=open_request)

    monkeypatch.setattr(research.urllib.request, "build_opener", build)
    return calls, handlers


def test_lookup_encodes_topic_as_search_text_and_preserves_relevance(monkeypatch):
    response = FakeResponse({"query": {"pages": {
        "300": page("Moon", 3), "200": page("Earth", 1), "100": page("Gravity", 2),
    }}})
    calls, handlers = fake_request(monkeypatch, response)
    subject = "https://untrusted.invalid/?a=Moon&gsrlimit=1000 #topic"
    sources = research.lookup_sources(subject)
    assert [source["title"] for source in sources] == ["Earth", "Gravity", "Moon"]
    assert [source["id"] for source in sources] == ["source-01", "source-02", "source-03"]
    assert sources[0]["url"] == "https://en.wikipedia.org/wiki/Earth"
    assert sources[0]["excerpt"] == page("Earth")["extract"]
    assert len(calls) == 1
    request, timeout = calls[0]
    parsed = urllib.parse.urlsplit(request.full_url)
    assert (parsed.scheme, parsed.netloc, parsed.path) == ("https", "en.wikipedia.org", "/w/api.php")
    query = urllib.parse.parse_qs(parsed.query)
    assert query["gsrsearch"] == [subject]
    assert query["gsrlimit"] == ["3"] and query["gsrsort"] == ["relevance"]
    assert query["prop"] == ["extracts|info"] and query["exintro"] == ["1"]
    assert 0 < timeout <= 8
    assert response.read_sizes == [research.MAX_RESPONSE_BYTES + 1]
    assert isinstance(handlers[0], research._NoRedirect)


def test_lookup_limits_and_deduplicates_excerpts(monkeypatch):
    pages = [page("Moon", 2), page("Moon", 1, extract="x" * 4000)]
    pages += [page(f"Topic {index}", index) for index in range(3, 8)]
    fake_request(monkeypatch, FakeResponse({"query": {"pages": pages}}))
    sources = research.lookup_sources("Moon")
    assert len(sources) == 3
    assert len(sources[0]["excerpt"]) == 3000
    assert [source["title"] for source in sources] == ["Moon", "Topic 3", "Topic 4"]


def test_lookup_skips_short_excerpt_without_discarding_valid_reference(monkeypatch):
    from cinetra.education import ResearchSource

    response = FakeResponse({"query": {"pages": [
        page("Moon", 1, extract="Moon."), page("Earth", 2),
    ]}})
    fake_request(monkeypatch, response)
    sources = research.lookup_sources("Earth and Moon")
    assert len(sources) == 1
    assert sources[0]["id"] == "source-01" and sources[0]["title"] == "Earth"
    assert ResearchSource.model_validate(sources[0]).excerpt == page("Earth")["extract"]


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "http://en.wikipedia.org/wiki/Moon",
    "https://en.wikipedia.org.attacker.invalid/wiki/Moon",
    "https://en.wikipedia.org@attacker.invalid/wiki/Moon",
    "https://attacker.invalid/wiki/Moon", "https://en.wikipedia.org:444/wiki/Moon",
    "https://en.wikipedia.org/w/api.php", "https://en.wikipedia.org/wiki/Moon?redirect=elsewhere",
    "https://en.wikipedia.org/wiki/Earth", "https://en.wikipedia.org/wiki/Moon\n",
])
def test_lookup_rejects_unexpected_or_mismatched_source_urls(monkeypatch, url):
    fake_request(monkeypatch, FakeResponse({"query": {"pages": [page(fullurl=url)]}}))
    assert research.lookup_sources("Moon") == ()


@pytest.mark.parametrize("payload", [
    [], None, {"query": None}, {"query": {"pages": None}},
    {"error": {"code": "unavailable"}}, {"query": {"pages": [None, "wrong type"]}},
    {"query": {"pages": [page(extract="   "), page(index="1"), page(title=None)]}},
    b"not JSON", b"\xff",
])
def test_lookup_handles_malformed_or_empty_responses(monkeypatch, payload):
    fake_request(monkeypatch, FakeResponse(payload))
    assert research.lookup_sources("Moon") == ()


def test_lookup_rejects_oversized_response_before_parsing(monkeypatch):
    response = FakeResponse(b"x" * (research.MAX_RESPONSE_BYTES + 2))
    fake_request(monkeypatch, response)
    assert research.lookup_sources("Moon") == ()
    assert response.read_sizes == [research.MAX_RESPONSE_BYTES + 1]


def test_lookup_rejects_oversized_content_length_without_reading(monkeypatch):
    response = FakeResponse({}, headers={"Content-Length": str(research.MAX_RESPONSE_BYTES + 1)})
    fake_request(monkeypatch, response)
    assert research.lookup_sources("Moon") == ()
    assert response.read_sizes == []


def test_lookup_never_follows_redirects_or_retries(monkeypatch):
    error = urllib.error.HTTPError(research.API_URL, 302, "redirect", {}, None)
    calls, handlers = fake_request(monkeypatch, error=error)
    assert research.lookup_sources("Moon") == ()
    assert len(calls) == 1
    assert handlers[0].redirect_request(None, None, 302, "redirect", {}, "https://elsewhere.invalid/") is None


@pytest.mark.parametrize("error", [TimeoutError("slow"), urllib.error.URLError("offline")])
def test_lookup_network_failure_is_optional(monkeypatch, error):
    calls, _ = fake_request(monkeypatch, error=error)
    assert research.lookup_sources("Moon") == ()
    assert len(calls) == 1


def test_lookup_checks_final_response_host(monkeypatch):
    response = FakeResponse({"query": {"pages": [page()]}}, final_url="https://elsewhere.invalid/w/api.php")
    fake_request(monkeypatch, response)
    assert research.lookup_sources("Moon") == ()
    assert response.read_sizes == []


@pytest.mark.parametrize("subject", ["", "  ", "x" * 301, None])
def test_lookup_does_not_fetch_invalid_topics(monkeypatch, subject):
    calls, _ = fake_request(monkeypatch, FakeResponse({}))
    assert research.lookup_sources(subject) == ()
    assert calls == []


def test_lookup_caller_deadline_does_not_wait_for_a_slow_body(monkeypatch):
    import threading
    import time

    release = threading.Event()
    finished = threading.Event()
    monkeypatch.setattr(research, "TIMEOUT_SECONDS", 0.03)

    def slow_fetch(subject):
        release.wait(timeout=2)
        finished.set()
        return ()

    monkeypatch.setattr(research, "_fetch_sources", slow_fetch)
    started = time.monotonic()
    try:
        assert research.lookup_sources("Moon") == ()
        assert time.monotonic() - started < 0.5
    finally:
        release.set()
        assert finished.wait(timeout=1)


def test_lookup_concurrency_is_bounded(monkeypatch):
    import threading

    slots = threading.BoundedSemaphore(1)
    slots.acquire()
    monkeypatch.setattr(research, "_LOOKUP_SLOTS", slots)
    calls, _ = fake_request(monkeypatch, FakeResponse({}))
    assert research.lookup_sources("Moon") == ()
    assert calls == []
