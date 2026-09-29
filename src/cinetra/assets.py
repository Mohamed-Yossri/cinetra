"""Bounded Wikimedia raster retrieval with reusable-license provenance.

SVGs are accepted only through the raster thumbnail supplied by Imageinfo;
SVG source, arbitrary remote URLs and downloaded code are never executed.
"""

import hashlib
import html
import io
import json
import re
import time
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

from PIL import Image


USER_AGENT = "Cinetra/0.3 (educational video tool; https://github.com/Mohamed-Yossri/cinetra)"
ALLOWED_LICENSES = {"Public domain", "CC0", "CC BY 4.0", "CC BY 3.0"}
RASTER_MIMES = {"image/jpeg", "image/png", "image/webp"}
MAX_RESPONSE = 512_000
MAX_DOWNLOAD = 10_000_000
MAX_PIXELS = 25_000_000
MAX_CANDIDATES = 8
MAX_SECONDS = 35
_STOP = set("""a an the and or of to for in on at by with from into over under as is are
was were be being been this that these those it its their your our how what why when
can will would could should about through than then using used use show shows showing
shown illustrate illustrating illustration image photo photograph picture visual scene
cinematic shot beautiful detailed realistic high quality resolution background foreground
transparent png jpg jpeg svg animated animation simple clean modern close up view
explain explains explanation depicting depicts featuring include includes including
forms forming moving moves movement slowly colorful colour color large small very
""".split())
_UNSUITABLE = re.compile(r"\b(?:logo|logotype|seal|emblem|flag|coat of arms|wordmark|symbol|icon|poster|brochure|book cover|title page|scan|screenshot)\b", re.I)


def _plain(value: object) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).strip()


def search_queries(query: str) -> tuple[str, ...]:
    """Strip sentence/style words; never send raw prompts or search operators."""
    query = re.sub(r"\bSVM\b", "support vector machine", query, flags=re.I)
    words = []
    for word in re.findall(r"[A-Za-z][A-Za-z0-9-]*", query[:2000]):
        word = word.lower().strip("-")
        if len(word) > 1 and word not in _STOP and word not in words:
            words.append(word)
    if not words:
        return ()
    primary = " ".join(words[:8])
    # A shorter second query helps when even a concise three-word query contains
    # a modifier that Commons treats as the main subject (for example,
    # ``blue sky daytime``). Keep three subject words for longer prompts, but
    # relax a three-word query to its two-word core.
    short = " ".join(words[:3] if len(words) > 3 else words[:2])
    return (primary,) if primary == short else (primary, short)


def _wikimedia_url(url: str, *, download=False) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        hosts = {"upload.wikimedia.org", "thumb.wikimedia.org"}
        if not download:
            hosts.add("commons.wikimedia.org")
        return (parsed.scheme == "https" and parsed.hostname in hosts
                and not parsed.username and not parsed.password
                and parsed.port in (None, 443) and not parsed.fragment)
    except (ValueError, TypeError):
        return False


class _CommonsRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 3
    max_repeats = 1

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _wikimedia_url(newurl):
            raise ValueError("Image redirect left Wikimedia")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read(opener, url: str, limit: int, deadline: float) -> bytes:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Image lookup budget exhausted")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(request, timeout=min(10, remaining)) as response:
        final_url = response.geturl()
        if not _wikimedia_url(final_url):
            raise ValueError("Image response left Wikimedia")
        length = response.headers.get("Content-Length")
        if length and int(length) > limit:
            raise ValueError("Image response is too large")
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Image response is too large")
    return payload


def _relevant(page: dict, info: dict, terms: str) -> bool:
    title = _plain(page.get("title", "")).replace("_", " ")
    if _UNSUITABLE.search(title):
        return False
    description = _plain(info.get("extmetadata", {}).get("ImageDescription", {}).get("value", ""))[:4000]
    if _UNSUITABLE.search(description):
        return False
    haystack = set(re.findall(r"[a-z0-9]+", (title + " " + description).lower()))
    keywords = set(re.findall(r"[a-z0-9]+", terms.lower()))
    # Category words are redundant beside a specific named body. For example,
    # Apollo 17's famous Earth photo says Earth but need not also say "planet".
    if keywords & {"earth", "mars", "venus", "mercury", "jupiter", "saturn", "uranus", "neptune"}:
        keywords -= {"planet", "planets", "world"}
    # Match subject words, not every adjective in the planner's sentence. Require
    # two independent matches for multiword subjects to reject generic noise.
    matched = {word for word in keywords if word in haystack or (word.endswith("s") and word[:-1] in haystack)}
    return bool(matched) and len(matched) >= min(2, len(keywords))


def _rank(page: dict) -> int:
    rank = page.get("index")
    return rank if isinstance(rank, int) else 999


def _metadata(page: dict, terms: str) -> tuple[dict, str] | None:
    info = page.get("imageinfo", [{}])[0]
    ext = info.get("extmetadata", {})
    license_name = _plain(ext.get("LicenseShortName", {}).get("value", ""))
    if license_name not in ALLOWED_LICENSES or not _relevant(page, info, terms):
        return None
    mime = info.get("mime")
    if mime == "image/svg+xml":
        if info.get("thumbmime") not in RASTER_MIMES:
            return None
        source = info.get("thumburl")
    elif mime in RASTER_MIMES:
        source = info.get("thumburl") or info.get("url")
        if info.get("thumburl") and info.get("thumbmime", mime) not in RASTER_MIMES:
            return None
    else:
        return None
    if not source or not _wikimedia_url(source, download=True):
        return None
    description_url = info.get("descriptionurl", "")
    parsed = urllib.parse.urlsplit(description_url)
    if not (_wikimedia_url(description_url) and parsed.hostname == "commons.wikimedia.org" and parsed.path.startswith("/wiki/File:")):
        return None
    license_url = html.unescape(ext.get("LicenseUrl", {}).get("value", ""))
    license_link = urllib.parse.urlsplit(license_url)
    if (license_link.scheme not in ("https", "http") or license_link.hostname not in ("creativecommons.org", "www.creativecommons.org")
            or license_link.username or license_link.password or license_link.port not in (None, 80, 443)):
        license_url = description_url
    return {"title": str(page["title"]), "url": description_url, "license": license_name,
            "license_url": license_url, "download_url": source,
            "artist": _plain(ext.get("Artist", {}).get("value", "")),
            "credit": _plain(ext.get("Credit", {}).get("value", "")),
            "modifications": "Resized, cropped or animated for the video"}, source


def _validate_raster(data: bytes, transparent: bool) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data)) as picture:
            if picture.format not in {"PNG", "JPEG", "WEBP"} or getattr(picture, "n_frames", 1) != 1:
                raise ValueError("Only still raster images are supported")
            if picture.width * picture.height > MAX_PIXELS or min(picture.size) < 240 or max(picture.size) < 480:
                raise ValueError("Image dimensions are unsuitable")
            picture.verify()
        with Image.open(io.BytesIO(data)) as picture:
            picture.load()
            if transparent:
                alpha = picture.convert("RGBA").getchannel("A")
                histogram = alpha.histogram()
                pixels = picture.width * picture.height
                # At least 2% actual transparent background and 5% visible object;
                # a single transparent pixel or an empty image is not a cutout.
                if sum(histogram[:161]) / pixels < .02 or sum(histogram[200:]) / pixels < .05:
                    raise ValueError("Image has no usable transparent object")


def licensed_image(query: str, destination: Path, *, transparent=False, diagnostics: dict | None = None) -> dict | None:
    """Try two concise Commons searches and at most eight candidates in total.

    The optional diagnostic record contains only fixed categories/counts, never
    exception text or remote response bodies. No rejected file is written.
    """
    report = diagnostics if diagnostics is not None else {}
    report.update(status="no_match", queries=0, candidates=0, rejected=0, failures=0)
    deadline = time.monotonic() + MAX_SECONDS
    opener = urllib.request.build_opener(_CommonsRedirects())
    seen = set()
    queries = search_queries(query)
    # Request transparent artwork explicitly, then allow a plain subject search
    # because Commons descriptions often omit that word. Real alpha is always
    # validated after download; the search term alone never establishes a cutout.
    if transparent and len(queries) == 1:
        queries = (queries[0], queries[0])
    per_query = MAX_CANDIDATES if len(queries) == 1 else MAX_CANDIDATES // 2
    for query_index, terms in enumerate(queries):
        if time.monotonic() >= deadline or report["candidates"] >= MAX_CANDIDATES:
            break
        search = terms + " transparent" if transparent and query_index == 0 else terms
        params = {"action": "query", "generator": "search", "gsrsearch": search,
                  "gsrnamespace": 6, "gsrlimit": per_query, "prop": "imageinfo",
                  "iiprop": "url|extmetadata|mime|thumbmime", "iiurlwidth": 1280,
                  "iiextmetadatalanguage": "en", "format": "json"}
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
        report["queries"] += 1
        try:
            pages = json.loads(_read(opener, url, MAX_RESPONSE, deadline)).get("query", {}).get("pages", {})
            pages = sorted((page for page in pages.values() if isinstance(page, dict)),
                           key=_rank)[:per_query]
        except (OSError, ValueError, TypeError, AttributeError):
            report["failures"] += 1
            continue
        for page in pages:
            if time.monotonic() >= deadline or report["candidates"] >= MAX_CANDIDATES:
                break
            title = str(page.get("title", ""))
            if title in seen:
                continue
            seen.add(title)
            report["candidates"] += 1
            try:
                selected = _metadata(page, terms)
                if selected is None:
                    report["rejected"] += 1
                    continue
                metadata, source = selected
                data = _read(opener, source, MAX_DOWNLOAD, deadline)
                _validate_raster(data, transparent)
                # Preserve original raster bytes and their provenance/hash. The
                # renderer opens by content, so a .jpg destination may hold PNG.
                destination.write_bytes(data)
                metadata["sha256"] = hashlib.sha256(data).hexdigest()
                report["status"] = "selected"
                return metadata
            except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError,
                    Image.DecompressionBombError, Image.DecompressionBombWarning):
                report["failures"] += 1
                continue
    if time.monotonic() >= deadline:
        report["status"] = "time_budget"
    elif report["failures"] and not report["candidates"]:
        report["status"] = "lookup_failed"
    return None
