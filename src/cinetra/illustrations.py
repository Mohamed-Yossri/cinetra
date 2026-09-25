"""Optional local Z-Image still illustrations, isolated from the web Python env.

Installation is explicit and GPU-host-only. Rendering is offline, uses pinned
Safetensors and trusted code, and never downloads or calls an image API.
"""

import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageStat

from .process import run_captured


MODEL_ID = "Tongyi-MAI/Z-Image-Turbo"
MODEL_REVISION = "f332072aa78be7aecdf3ee76d5c247082da564a6"
RECIPE_VERSION = 1
SEED = 42
SIZE = 512
STEPS = 9
TIMEOUT = 300


class IllustrationUnavailable(RuntimeError):
    """A safe, actionable local-provider failure; never raw model output."""


def runtime_home() -> Path:
    return Path(os.environ.get("CINETRA_ILLUSTRATION_HOME") or os.environ.get("CINETRA_DATA_DIR")
                or Path(__file__).resolve().parents[2] / "data").resolve()


def illustration_available() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    root = runtime_home()
    if not (root / "illustration-env/bin/python").is_file():
        return False
    try:
        manifest = json.loads((root / "models/z-image-turbo/cinetra-model.json").read_text())
        return manifest.get("model") == MODEL_ID and manifest.get("revision") == MODEL_REVISION
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def _recipe(prompt: str, style) -> dict:
    prompt = " ".join(str(prompt).split())
    if not 3 <= len(prompt) <= 2000:
        raise ValueError("Illustration prompts must contain 3 to 2000 characters")
    palette = {}
    for key in ("background", "foreground", "accent"):
        color = style.get(key) if isinstance(style, dict) else getattr(style, key, None)
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Illustrations require a valid approved palette")
        palette[key] = color.lower()
    return {"model": MODEL_ID, "revision": MODEL_REVISION, "recipe_version": RECIPE_VERSION,
            "subject": prompt, "palette": palette, "seed": SEED, "width": SIZE,
            "height": SIZE, "steps": STEPS, "guidance_scale": 0.0}


def _validated_image(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8_000_000:
        raise IllustrationUnavailable("The illustration output is missing or invalid")
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != (SIZE, SIZE):
                raise ValueError("Unexpected illustration format")
            image.verify()
        with Image.open(path) as image:
            if max(ImageStat.Stat(image.convert("RGB")).stddev) < 2:
                raise ValueError("Blank illustration")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise IllustrationUnavailable("The illustration failed image validation") from exc
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _runtime_environment(work: Path) -> dict:
    # Avoid the studio HOME, tokens, API keys, proxy credentials and Python path.
    # The trusted runner loads only local files with remote code disabled.
    return {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(work),
            "TMPDIR": str(work), "HF_HOME": str(work / "hf"),
            "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
            "TOKENIZERS_PARALLELISM": "false", "OMP_NUM_THREADS": "4",
            "PYTHONNOUSERSITE": "1", "DO_NOT_TRACK": "1"}


def _provenance() -> dict:
    return {"kind": "generated_illustration", "label": "AI-generated illustration",
            "title": "Generated concept illustration", "url": "https://huggingface.co/" + MODEL_ID,
            "license": "Model: Apache-2.0; generated illustration",
            "license_url": "https://huggingface.co/" + MODEL_ID + "/blob/" + MODEL_REVISION + "/README.md",
            "artist": "Cinetra / local Z-Image-Turbo", "credit": "Illustrative artwork; not factual evidence",
            "modifications": "Generated locally; mapped to the approved palette; animated in the video"}


def _timing(measured: dict) -> dict:
    limits = {"load_seconds": TIMEOUT, "generation_seconds": TIMEOUT, "peak_vram_mib": 1_000_000}
    timing = {}
    for name, limit in limits.items():
        value = measured[name]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or not 0 <= value <= limit):
            raise ValueError("Invalid illustration metrics")
        timing[name] = float(value)
    if timing["load_seconds"] + timing["generation_seconds"] > TIMEOUT:
        raise ValueError("Illustration metrics exceed the worker lifetime")
    return timing


def _cached_report(path: Path, image: Path, recipe: dict) -> dict:
    if path.is_symlink() or path.stat().st_size > 32_000:
        raise ValueError("Invalid illustration cache metadata")
    report = json.loads(path.read_text(encoding="utf-8"))
    expected = {**recipe, **_provenance()}
    if not isinstance(report, dict) or any(
            type(report.get(key)) is not type(value) or report.get(key) != value
            for key, value in expected.items()):
        raise ValueError("Cached illustration provenance does not match the approved recipe")
    sha256 = _validated_image(image)
    if report.get("sha256") != sha256:
        raise ValueError("Cached illustration bytes do not match their provenance")
    # Return only validated values. Unknown cache fields cannot enter manifests
    # or exports, and missing source-credit fields force regeneration.
    return {**expected, **_timing(report), "sha256": sha256}


def generate_illustration(prompt: str, style, destination: Path, *, transparent=False) -> dict:
    """Produce a palette-mapped illustrative still, or raise a visible failure.

    Transparent generation/background removal is deliberately not claimed.
    Cache identity includes approved subject, palette, pinned model and recipe;
    identical retries reuse the exact verified image bytes.
    """
    if transparent:
        raise IllustrationUnavailable("Generated transparent cutouts are not installed")
    recipe = _recipe(prompt, style)
    if not illustration_available():
        raise IllustrationUnavailable("Local illustration models are not installed on this GPU host")
    root = runtime_home()
    cache = root / "illustration-cache"
    cache.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(json.dumps(recipe, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    cached_image = cache / f"{digest}.png"
    cached_report = cache / f"{digest}.json"
    cache_hit = cached_image.is_file() and cached_report.is_file()
    report = None
    if cache_hit:
        try:
            report = _cached_report(cached_report, cached_image, recipe)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IllustrationUnavailable):
            cache_hit = False
    if not cache_hit:
        script = Path(__file__).resolve().parents[2] / "scripts/generate-illustration.py"
        if not script.is_file():
            raise IllustrationUnavailable("Local illustration runner is unavailable")
        with tempfile.TemporaryDirectory(prefix="illustration-", dir=cache) as temporary:
            work = Path(temporary)
            request = work / "request.json"
            request.write_text(json.dumps(recipe), encoding="utf-8")
            output = work / "image.png"
            metrics = work / "metrics.json"
            try:
                result = run_captured([root / "illustration-env/bin/python", "-I", script,
                                       "--request", request, "--model", root / "models/z-image-turbo",
                                       "--output", output, "--metrics", metrics],
                                      cwd=work, env=_runtime_environment(work), timeout=TIMEOUT,
                                      output_limit=128_000)
            except (OSError, RuntimeError) as exc:
                raise IllustrationUnavailable("Local illustration rendering exceeded its resource limit") from exc
            if result.returncode:
                # Private diagnostics stay in ignored runtime storage; the
                # website receives only the fixed message below.
                (cache / f"{digest}.log").write_text(
                    getattr(result, "stdout", "") + getattr(result, "stderr", ""), encoding="utf-8")
                raise IllustrationUnavailable("Local illustration rendering failed on the GPU")
            sha256 = _validated_image(output)
            try:
                measured = json.loads(metrics.read_text())
                # Only selected numeric values escape the trusted runner.
                timing = _timing(measured)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise IllustrationUnavailable("Local illustration rendering did not finish validation") from exc
            report = {**recipe, **timing, **_provenance(), "sha256": sha256}
            # Each complete artifact is installed atomically. Single render
            # worker owns GPU use; no web request invokes model inference.
            output.replace(cached_image)
            report_file = work / "report.json"
            report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
            report_file.replace(cached_report)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached_image, destination)
    return {**report, "cache_hit": cache_hit}
