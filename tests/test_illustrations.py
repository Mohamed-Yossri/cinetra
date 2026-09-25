import json
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from cinetra import illustrations
from cinetra.contracts import StyleContract


@pytest.fixture
def installed(monkeypatch, tmp_path):
    monkeypatch.setenv("CINETRA_ILLUSTRATION_HOME", str(tmp_path))
    python = tmp_path / "illustration-env/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text("test runtime")
    model = tmp_path / "models/z-image-turbo"
    model.mkdir(parents=True)
    (model / "cinetra-model.json").write_text(json.dumps({
        "model": illustrations.MODEL_ID, "revision": illustrations.MODEL_REVISION,
    }))
    return tmp_path


def fake_render(args, **kwargs):
    assert kwargs["timeout"] == 300
    assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
    assert kwargs["env"]["TRANSFORMERS_OFFLINE"] == "1"
    assert kwargs["env"].get("NVIDIA_KEY") is None
    assert kwargs["env"].get("HF_TOKEN") is None
    args = [str(arg) for arg in args]
    assert "-I" in args
    output = args[args.index("--output") + 1]
    image = Image.new("RGB", (512, 512), "#101827")
    ImageDraw.Draw(image).ellipse((80, 80, 432, 432), fill="#55DDCC")
    image.save(output, format="PNG")
    metrics = args[args.index("--metrics") + 1]
    from pathlib import Path
    Path(metrics).write_text(json.dumps({"load_seconds": 1, "generation_seconds": 2, "peak_vram_mib": 12000}))
    return SimpleNamespace(returncode=0)


def test_runtime_requires_exact_pinned_model(installed):
    assert illustrations.illustration_available()
    marker = installed / "models/z-image-turbo/cinetra-model.json"
    marker.write_text(json.dumps({"model": illustrations.MODEL_ID, "revision": "different"}))
    assert not illustrations.illustration_available()


def test_no_runtime_and_cutout_fail_explicitly(monkeypatch, tmp_path):
    monkeypatch.setenv("CINETRA_ILLUSTRATION_HOME", str(tmp_path))
    with pytest.raises(illustrations.IllustrationUnavailable, match="not installed"):
        illustrations.generate_illustration("robot", StyleContract(), tmp_path / "output.png")
    with pytest.raises(illustrations.IllustrationUnavailable, match="transparent"):
        illustrations.generate_illustration("robot", StyleContract(), tmp_path / "output.png", transparent=True)


def test_cache_reuses_exact_asset_and_palette_changes_invalidate_it(monkeypatch, installed):
    calls = []
    def render(args, **kwargs):
        calls.append(args)
        return fake_render(args, **kwargs)
    monkeypatch.setattr(illustrations, "run_captured", render)
    output = installed / "output.png"
    first = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    second = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    assert not first["cache_hit"] and second["cache_hit"]
    assert first["sha256"] == second["sha256"] and len(calls) == 1
    assert first["label"] == "AI-generated illustration"
    assert first["revision"] == illustrations.MODEL_REVISION
    illustrations.generate_illustration("A friendly robot", StyleContract(accent="#aa5500"), output)
    assert len(calls) == 2


def test_corrupted_cached_image_is_not_reused(monkeypatch, installed):
    calls = []
    def render(args, **kwargs):
        calls.append(args)
        return fake_render(args, **kwargs)
    monkeypatch.setattr(illustrations, "run_captured", render)
    output = installed / "output.png"
    illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    next((installed / "illustration-cache").glob("*.png")).write_bytes(b"bad image")
    result = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    assert not result["cache_hit"] and len(calls) == 2


@pytest.mark.parametrize("corruption", [
    "hash_only", "missing_credit", "wrong_subject", "wrong_palette", "wrong_revision",
    "wrong_recipe", "wrong_source", "wrong_hash", "missing_metric", "nan_metric",
    "infinite_metric", "negative_metric", "boolean_metric", "over_lifetime",
])
def test_invalid_cache_provenance_regenerates(monkeypatch, installed, corruption):
    calls = []
    def render(args, **kwargs):
        calls.append(args)
        return fake_render(args, **kwargs)
    monkeypatch.setattr(illustrations, "run_captured", render)
    output = installed / "output.png"
    original = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    path = next((installed / "illustration-cache").glob("*.json"))
    report = json.loads(path.read_text())
    if corruption == "hash_only":
        report = {"sha256": report["sha256"]}
    elif corruption == "missing_credit":
        del report["license"]
    elif corruption == "wrong_subject":
        report["subject"] = "A different subject"
    elif corruption == "wrong_palette":
        report["palette"]["accent"] = "#123456"
    elif corruption == "wrong_revision":
        report["revision"] = "wrong revision"
    elif corruption == "wrong_recipe":
        report["seed"] += 1
    elif corruption == "wrong_source":
        report["license_url"] = "https://unrelated.example/license"
    elif corruption == "wrong_hash":
        report["sha256"] = "0" * 64
    elif corruption == "missing_metric":
        del report["generation_seconds"]
    else:
        report["generation_seconds"] = {
            "nan_metric": float("nan"), "infinite_metric": float("inf"),
            "negative_metric": -1, "boolean_metric": True, "over_lifetime": 300,
        }[corruption]
    path.write_text(json.dumps(report))
    result = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    assert not result["cache_hit"] and len(calls) == 2
    assert result["subject"] == original["subject"]
    assert result["license_url"] == original["license_url"]
    assert result["generation_seconds"] == original["generation_seconds"]


def test_unknown_cache_fields_do_not_escape_provenance(monkeypatch, installed):
    monkeypatch.setattr(illustrations, "run_captured", fake_render)
    output = installed / "output.png"
    illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    path = next((installed / "illustration-cache").glob("*.json"))
    report = json.loads(path.read_text())
    report["unexpected"] = "do not export"
    path.write_text(json.dumps(report))
    result = illustrations.generate_illustration("A friendly robot", StyleContract(), output)
    assert result["cache_hit"] and "unexpected" not in result


def test_subprocess_failure_never_exposes_model_output(monkeypatch, installed):
    monkeypatch.setattr(illustrations, "run_captured", lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr="private detail"))
    with pytest.raises(illustrations.IllustrationUnavailable, match="failed on the GPU") as error:
        illustrations.generate_illustration("A robot", StyleContract(), installed / "output.png")
    assert "private" not in str(error.value)


def test_blank_gpu_output_cannot_be_cached_as_success(monkeypatch, installed):
    def blank(args, **kwargs):
        result = fake_render(args, **kwargs)
        values = [str(arg) for arg in args]
        Image.new("RGB", (512, 512), "black").save(values[values.index("--output") + 1])
        return result
    monkeypatch.setattr(illustrations, "run_captured", blank)
    with pytest.raises(illustrations.IllustrationUnavailable, match="validation"):
        illustrations.generate_illustration("A robot", StyleContract(), installed / "output.png")
    assert not list((installed / "illustration-cache").glob("*.png"))


@pytest.mark.parametrize("prompt", ["", "a", "x" * 2001])
def test_invalid_prompt_rejected_before_loading(prompt, installed):
    with pytest.raises(ValueError):
        illustrations.generate_illustration(prompt, StyleContract(), installed / "output.png")


def test_invalid_palette_rejected(installed):
    with pytest.raises(ValueError, match="palette"):
        illustrations.generate_illustration("robot", {"background": "bad"}, installed / "output.png")


def test_environment_does_not_inherit_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_TOKEN", "private")
    monkeypatch.setenv("NVIDIA_KEY", "private")
    monkeypatch.setenv("HTTPS_PROXY", "private")
    result = illustrations._runtime_environment(tmp_path)
    assert all("private" not in value for value in result.values())
    assert result["HOME"] == str(tmp_path)
