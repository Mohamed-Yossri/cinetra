import hashlib
import io
import json
import urllib.parse
import urllib.request

import pytest
from PIL import Image, ImageDraw

from cinetra import assets


def raster(*, cutout=False, size=(640, 480)):
    image = Image.new("RGBA" if cutout else "RGB", size, (0, 0, 0, 0) if cutout else "teal")
    if cutout:
        ImageDraw.Draw(image).ellipse((100, 100, 400, 400), fill="teal")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def page(title="File:Water clouds.png", *, index=1, mime="image/png", license="CC BY 4.0"):
    return {"title": title, "index": index, "imageinfo": [{
        "mime": mime, "thumbmime": "image/png",
        "url": "https://upload.wikimedia.org/original/" + title[5:],
        "thumburl": "https://upload.wikimedia.org/thumb/" + title[5:] + ".png",
        "descriptionurl": "https://commons.wikimedia.org/wiki/" + title,
        "extmetadata": {"LicenseShortName": {"value": license},
                        "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                        "Artist": {"value": "<a>Example &amp; " + "credit " * 80 + "</a>"},
                        "Credit": {"value": "<b>Original collection</b>"}}
    }]}


class Response(io.BytesIO):
    def __init__(self, data, url, headers=None):
        super().__init__(data)
        self.url = url
        self.headers = headers or {}

    def geturl(self):
        return self.url


class Opener:
    def __init__(self, pages, images=None):
        self.pages = pages
        self.images = images or {}
        self.requests = []

    def open(self, request, timeout):
        assert 0 < timeout <= 10
        url = request.full_url
        self.requests.append(url)
        if "api.php?" in url:
            pages = self.pages.pop(0) if isinstance(self.pages, list) else self.pages
            value = json.dumps({"query": {"pages": pages}}).encode()
        else:
            value = self.images.get(url, raster())
        if isinstance(value, Exception):
            raise value
        return Response(value, url)


def install(monkeypatch, pages, images=None):
    opener = Opener(pages, images)
    monkeypatch.setattr(assets.urllib.request, "build_opener", lambda *_: opener)
    return opener


def test_sentence_queries_strip_visual_fluff_and_bound_words():
    queries = assets.search_queries("Show a cinematic high quality photograph of water clouds forming over mountains and valleys in sunlight.")
    assert queries == ("water clouds mountains valleys sunlight", "water clouds mountains")
    assert all(len(query.split()) <= 8 for query in assets.search_queries(" ".join("term" + str(i) for i in range(40))))
    assert assets.search_queries("Explain how SVM works") == ("support vector machine works", "support vector machine")
    assert assets.search_queries("blue sky daytime") == ("blue sky daytime", "blue sky")
    assert assets.search_queries("a simple photo") == ()


def test_search_uses_rasterized_svg_and_keeps_full_attribution(monkeypatch, tmp_path):
    candidate = page("File:Water clouds.svg", mime="image/svg+xml")
    opener = install(monkeypatch, {"1": candidate})
    destination = tmp_path / "photo.jpg"
    diagnostics = {}
    result = assets.licensed_image("water clouds", destination, diagnostics=diagnostics)
    assert result and destination.read_bytes() == raster()
    assert result["sha256"] == hashlib.sha256(raster()).hexdigest()
    assert len(result["artist"]) > 400 and "<a>" not in result["artist"]
    assert "Example & " in result["artist"]
    assert result["credit"] == "Original collection"
    assert diagnostics["status"] == "selected"
    assert opener.requests[-1].endswith(".svg.png")
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(opener.requests[0]).query)
    assert "thumbmime" in query["iiprop"][0] and "filetype:bitmap" not in query["gsrsearch"][0]


def test_current_commons_thumbnail_host_is_allowed(monkeypatch, tmp_path):
    candidate = page()
    candidate["imageinfo"][0]["thumburl"] = "https://thumb.wikimedia.org/wikipedia/commons/thumb/water.png?utm_source=commons.wikimedia.org"
    install(monkeypatch, {"1": candidate})
    result = assets.licensed_image("water clouds", tmp_path / "asset")
    assert result and result["download_url"].startswith("https://thumb.wikimedia.org/")


def test_corrupt_or_failed_candidate_does_not_hide_good_sibling(monkeypatch, tmp_path):
    broken = page("File:Water clouds broken.png")
    good = page("File:Water clouds good.png", index=2)
    images = {broken["imageinfo"][0]["thumburl"]: OSError("private request detail")}
    install(monkeypatch, {"1": broken, "2": good}, images)
    diagnostics = {}
    result = assets.licensed_image("water clouds", tmp_path / "asset", diagnostics=diagnostics)
    assert result["title"] == good["title"]
    assert diagnostics["failures"] == 1
    assert "private" not in json.dumps(diagnostics)


def test_malformed_candidate_metadata_does_not_abort_search(monkeypatch, tmp_path):
    malformed = {"title": "File:Bad water clouds.png", "index": "invalid", "imageinfo": []}
    valid = page()
    install(monkeypatch, {"1": malformed, "2": valid})
    result = assets.licensed_image("water clouds", tmp_path / "asset")
    assert result["title"] == valid["title"]


@pytest.mark.parametrize("change", [
    {"mime": "image/svg+xml", "thumbmime": "image/svg+xml"},
    {"mime": "application/pdf"},
    {"thumburl": "https://upload.wikimedia.org.evil.example/file.png"},
    {"thumburl": "https://upload.wikimedia.org:8443/file.png"},
    {"descriptionurl": "https://evil.example/wiki/File:Water_clouds.png"},
])
def test_unsafe_or_non_raster_candidate_is_rejected(monkeypatch, tmp_path, change):
    candidate = page()
    candidate["imageinfo"][0].update(change)
    opener = install(monkeypatch, {"1": candidate})
    destination = tmp_path / "asset"
    assert assets.licensed_image("water clouds", destination) is None
    assert not destination.exists() and len(opener.requests) == 1


@pytest.mark.parametrize("title", ["File:Water clouds logo.png", "File:Water clouds flag.svg", "File:Water clouds symbol.svg", "File:Random meeting.png"])
def test_irrelevant_symbols_and_unrelated_images_are_rejected(monkeypatch, tmp_path, title):
    opener = install(monkeypatch, {"1": page(title)})
    assert assets.licensed_image("water clouds", tmp_path / "asset") is None
    assert len(opener.requests) == 1


def test_specific_subject_does_not_need_redundant_category_word(monkeypatch, tmp_path):
    candidate = page("File:The Earth seen from Apollo 17.jpg", mime="image/jpeg", license="Public domain")
    install(monkeypatch, {"1": candidate})
    result = assets.licensed_image("Earth planet", tmp_path / "asset")
    assert result["title"] == candidate["title"]


def test_description_rejects_branding_hidden_by_innocent_filename(monkeypatch, tmp_path):
    candidate = page("File:Banana Joe.svg", mime="image/svg+xml", license="Public domain")
    candidate["imageinfo"][0]["extmetadata"]["ImageDescription"] = {"value": "Title logo for the film Banana Joe"}
    opener = install(monkeypatch, {"1": candidate})
    assert assets.licensed_image("Banana", tmp_path / "asset") is None
    assert len(opener.requests) == 1


def test_cutout_requires_real_alpha_but_not_every_prompt_word(monkeypatch, tmp_path):
    opaque = page("File:Water clouds opaque.png")
    good = page("File:Water clouds cutout.png", index=2)
    install(monkeypatch, {"1": opaque, "2": good}, {good["imageinfo"][0]["thumburl"]: raster(cutout=True)})
    result = assets.licensed_image("Water clouds high quality transparent photo", tmp_path / "asset", transparent=True)
    assert result["title"] == good["title"]


def test_second_query_is_shorter_and_candidates_capped(monkeypatch, tmp_path):
    first = {str(i): page(f"File:Water clouds logo {i}.png", index=i) for i in range(10)}
    second = {str(i): page(f"File:Water clouds flag {i}.png", index=i) for i in range(10)}
    opener = install(monkeypatch, [first, second])
    diagnostics = {}
    assert assets.licensed_image("water clouds mountains valleys", tmp_path / "asset", diagnostics=diagnostics) is None
    assert diagnostics["queries"] == 2 and diagnostics["candidates"] == 8
    queries = [urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["gsrsearch"][0] for url in opener.requests]
    assert queries == ["water clouds mountains valleys", "water clouds mountains"]


def test_restrictive_license_rejected(monkeypatch, tmp_path):
    install(monkeypatch, {"1": page(license="CC BY-NC 4.0")})
    assert assets.licensed_image("water clouds", tmp_path / "asset") is None


def test_failed_download_never_overwrites_previous_destination(monkeypatch, tmp_path):
    candidate = page()
    install(monkeypatch, {"1": candidate}, {candidate["imageinfo"][0]["thumburl"]: b"<svg>not a raster</svg>"})
    destination = tmp_path / "asset"
    destination.write_bytes(b"previous asset")
    assert assets.licensed_image("water clouds", destination) is None
    assert destination.read_bytes() == b"previous asset"


def test_download_bytes_and_pixels_are_bounded(monkeypatch, tmp_path):
    candidate = page()
    monkeypatch.setattr(assets, "MAX_DOWNLOAD", 50)
    install(monkeypatch, {"1": candidate})
    assert assets.licensed_image("water clouds", tmp_path / "asset") is None
    monkeypatch.setattr(assets, "MAX_DOWNLOAD", 10_000_000)
    monkeypatch.setattr(assets, "MAX_PIXELS", 100)
    assert assets.licensed_image("water clouds", tmp_path / "asset") is None


def test_redirect_rejects_external_hosts_and_credentials():
    handler = assets._CommonsRedirects()
    request = urllib.request.Request("https://commons.wikimedia.org/w/api.php")
    for url in ("http://upload.wikimedia.org/file.png", "https://evil.example/file", "https://user@upload.wikimedia.org/file"):
        with pytest.raises(ValueError):
            handler.redirect_request(request, None, 302, "Moved", {}, url)


def test_expired_budget_never_calls_network(monkeypatch, tmp_path):
    opener = install(monkeypatch, {})
    monkeypatch.setattr(assets, "MAX_SECONDS", 0)
    diagnostics = {}
    assert assets.licensed_image("water clouds", tmp_path / "asset", diagnostics=diagnostics) is None
    assert diagnostics["status"] == "time_budget" and not opener.requests
