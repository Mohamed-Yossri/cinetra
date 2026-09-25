"""Bounded public reference lookup; excerpts are evidence to review, not fact checks.

The single-query search/extract API is documented at:
https://www.mediawiki.org/wiki/API:Search
https://www.mediawiki.org/wiki/Extension:TextExtracts#API
"""

import json
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


API_URL = "https://en.wikipedia.org/w/api.php"
MAX_RESPONSE_BYTES = 512 * 1024
MAX_EXCERPT_CHARS = 3000
TIMEOUT_SECONDS = 8
USER_AGENT = "Cinetra/0.2 (educational video tool; https://github.com/Mohamed-Yossri/cinetra)"
_LOOKUP_SLOTS = threading.BoundedSemaphore(2)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        # Even same-site redirects are unnecessary for the fixed API endpoint.
        # Returning None makes urllib raise HTTPError instead of contacting it.
        return None


def _article_url(value, title):
    if not isinstance(value, str) or not 1 <= len(value) <= 1000:
        return None
    if any(character.isspace() or ord(character) < 32 for character in value):
        return None
    try:
        parsed = urllib.parse.urlsplit(value)
    except ValueError:
        return None
    if (
        parsed.scheme != "https" or parsed.netloc != "en.wikipedia.org"
        or not parsed.path.startswith("/wiki/") or parsed.query or parsed.fragment
    ):
        return None
    # Keep the excerpt, title and link tied to the same returned article.
    article = urllib.parse.unquote(parsed.path[len("/wiki/"):]).replace("_", " ")
    if article != title.replace("_", " "):
        return None
    return value


def _normalize_sources(payload):
    if not isinstance(payload, dict) or "error" in payload:
        return ()
    query = payload.get("query")
    if not isinstance(query, dict):
        return ()
    pages = query.get("pages")
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not isinstance(pages, list):
        return ()
    candidates = []
    for page in pages:
        if not isinstance(page, dict) or "missing" in page or "invalid" in page:
            continue
        rank, page_id = page.get("index"), page.get("pageid")
        if type(rank) is not int or rank < 0 or type(page_id) is not int or page_id <= 0:
            continue
        if page.get("ns") != 0:
            continue
        title, excerpt = page.get("title"), page.get("extract")
        if not isinstance(title, str) or not isinstance(excerpt, str):
            continue
        title, excerpt = title.strip(), excerpt.strip()
        if not 1 <= len(title) <= 200 or len(excerpt) < 20:
            continue
        url = _article_url(page.get("fullurl"), title)
        if not url:
            continue
        candidates.append((rank, title, url, excerpt[:MAX_EXCERPT_CHARS]))
    sources, seen = [], set()
    # Generator page objects need not arrive in search relevance order.
    for _, title, url, excerpt in sorted(candidates):
        if url in seen:
            continue
        seen.add(url)
        sources.append({
            "id": f"source-{len(sources) + 1:02d}",
            "title": title, "url": url, "excerpt": excerpt,
        })
        if len(sources) == 3:
            break
    return tuple(sources)


def _fetch_sources(subject):
    params = {
        "action": "query", "generator": "search", "gsrsearch": subject.strip(),
        "gsrnamespace": 0, "gsrlimit": 3, "gsrsort": "relevance",
        "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exlimit": 3,
        "inprop": "url", "format": "json", "formatversion": 2,
    }
    request = urllib.request.Request(
        API_URL + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "identity"},
    )
    try:
        opener = urllib.request.build_opener(_NoRedirect())
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            # Defense in depth if a future handler accidentally follows redirects.
            final_url = urllib.parse.urlsplit(response.geturl())
            if (
                final_url.scheme != "https" or final_url.netloc != "en.wikipedia.org"
                or final_url.path != "/w/api.php" or response.status != 200
            ):
                return ()
            length = response.headers.get("Content-Length")
            if length is not None and not 0 <= int(length) <= MAX_RESPONSE_BYTES:
                return ()
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return ()
        return _normalize_sources(json.loads(body))
    except (OSError, ValueError, TypeError, RecursionError):
        # No provider response bodies, request headers or auth data are logged.
        return ()


def lookup_sources(subject: str) -> tuple[dict, ...]:
    """Return up to three reviewable lead excerpts from English Wikipedia.

    The topic is search text only. No user-supplied URL is fetched, redirects
    and retries are disabled, and response size and socket timeouts are capped.
    The caller waits at most eight seconds. At most two network tasks can exist
    per process, including any slow read that outlives the caller's deadline.
    Failed, busy or malformed lookups leave the lesson without references.
    Search relevance and a citation are never treated as proof of a claim.
    """
    if not isinstance(subject, str) or not 1 <= len(subject.strip()) <= 300:
        return ()
    slots = _LOOKUP_SLOTS
    if not slots.acquire(blocking=False):
        return ()
    started = time.monotonic()
    result = queue.Queue(maxsize=1)

    def fetch():
        try:
            result.put(_fetch_sources(subject))
        except Exception:
            # Research is optional; do not emit third-party response data from
            # an uncaught background-thread exception.
            result.put(())
        finally:
            slots.release()

    worker = threading.Thread(target=fetch, daemon=True, name="cinetra-reference-lookup")
    try:
        worker.start()
    except RuntimeError:
        slots.release()
        return ()
    try:
        return result.get(timeout=max(0, TIMEOUT_SECONDS - (time.monotonic() - started)))
    except queue.Empty:
        return ()
