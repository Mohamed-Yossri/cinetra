"""Trusted, data-only motion scenes; no generated JavaScript or remote assets."""

import base64
from io import BytesIO
import json
import math
import os
from pathlib import Path
import shutil
import stat

from PIL import Image

from .contracts import StyleContract
from .media import normalize, probe, validate
from .process import run_logged
from .visual_plan import MOTION_VISUALS, VisualPlan


MAX_ASSET_BYTES = 10 * 1024 * 1024
MAX_ASSET_PIXELS = 25_000_000


def _node_executable() -> Path:
    """SSH/service shells do not necessarily load nvm's interactive PATH."""
    found = shutil.which("node")
    if found:
        return Path(found).resolve()
    roots = (Path(__file__).resolve().parents[2], Path.home())
    for root in roots:
        fixed = [root / "data/tools/node/bin/node", root / ".local/bin/node", root / ".volta/bin/node"]
        managed = sorted((root / ".nvm/versions/node").glob("*/bin/node"), reverse=True)[:16]
        for candidate in fixed + managed:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate.resolve()
    raise RuntimeError("Node.js is unavailable on the renderer; install the project's Node runtime")


def _asset_data(asset: Path, *, cutout: bool, style: StyleContract) -> dict:
    """Decode a bounded local raster and embed only a fresh PNG in the browser."""
    if not isinstance(asset, Path):
        raise ValueError("Motion images must be local Path assets")
    metadata = asset.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_ASSET_BYTES:
        raise ValueError("Motion images must be bounded regular files")
    with asset.open("rb") as stream:
        raw = stream.read(MAX_ASSET_BYTES + 1)
    if len(raw) > MAX_ASSET_BYTES:
        raise ValueError("Motion image exceeded its size limit")
    with Image.open(BytesIO(raw)) as source:
        if source.format not in {"PNG", "JPEG", "WEBP"}:
            raise ValueError("Motion images require a PNG, JPEG or WebP raster")
        if source.width * source.height > MAX_ASSET_PIXELS:
            raise ValueError("Motion image exceeded its pixel limit")
        picture = source.convert("RGBA")
    if cutout:
        alpha = picture.getchannel("A")
        low, high = alpha.getextrema()
        if low == 255 or high == 0:
            raise ValueError("Cutout scenes require a visible transparent asset")
        # Remove transparent padding so the extracted object occupies the stage.
        bounds = alpha.getbbox()
        if bounds:
            picture = picture.crop(bounds)
    picture.thumbnail((style.width * 2, style.height * 2), Image.Resampling.LANCZOS)
    encoded = BytesIO()
    picture.save(encoded, format="PNG")
    return {"src": "data:image/png;base64," + base64.b64encode(encoded.getvalue()).decode("ascii"),
            "width": picture.width, "height": picture.height}


def _motion_spec(beat, style: StyleContract, duration: float, asset: Path | None = None):
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or not 2 <= duration <= 60:
        raise ValueError("Motion durations must be finite and between 2 and 60 seconds")
    raw_plan = getattr(beat, "visual_plan", None)
    if raw_plan is None:
        raise ValueError("Motion rendering requires an approved visual plan")
    plan = VisualPlan.model_validate(raw_plan)
    if plan.kind not in MOTION_VISUALS:
        raise ValueError("This visual plan needs another renderer")
    if plan.kind in {"network", "process", "comparison"} and len(plan.labels) < 2:
        raise ValueError("Structured motion needs at least two approved labels")
    title = getattr(beat, "heading", "")
    if not isinstance(title, str) or not 1 <= len(title) <= 80:
        raise ValueError("Motion scenes require a bounded approved heading")
    if plan.kind in {"image", "illustration", "cutout"} and asset is None:
        raise ValueError("Image, illustration and cutout scenes require a real local asset")
    result = {"scene": {"duration": duration, "title": title}, "style": style.model_dump(),
              "visual_plan": plan.model_dump(mode="json")}
    if asset is not None:
        result["asset"] = _asset_data(asset, cutout=plan.kind == "cutout", style=style)
    return result


def render_motion(beat, style: StyleContract, duration: float, directory: Path,
                  asset: Path | None = None) -> Path:
    """Render the approved fixed recipe over the entire measured narration span."""
    spec = _motion_spec(beat, style, duration, asset)
    project = Path(__file__).resolve().parents[2] / "revideo"
    if not (project / "node_modules").is_dir():
        raise RuntimeError("Revideo dependencies are unavailable on the renderer")
    node = _node_executable()
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    spec_path = directory / "motion-spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    # Neither credentials nor arbitrary environment settings reach Chromium.
    env = {name: os.environ[name] for name in ("PATH", "HOME", "LANG") if name in os.environ}
    env["PATH"] = str(node.parent) + os.pathsep + env.get("PATH", os.defpath)
    env["DISABLE_TELEMETRY"] = "true"
    run_logged([str(node), "render.mjs", str(spec_path), str(directory)], cwd=project,
               env=env, log=directory / "revideo.log", timeout=max(180, int(duration * 12)))
    _validate_raw_timing(directory / "raw.mp4", style, duration)
    clip = normalize(directory / "raw.mp4", directory / "clip.mp4", style, duration)
    errors, _ = validate(clip, style, duration)
    (directory / "motion-report.json").write_text(json.dumps({
        "renderer": "trusted_revideo", "kind": spec["visual_plan"]["kind"],
        "duration": duration, "errors": errors, "local_asset": asset is not None,
    }, indent=2), encoding="utf-8")
    if errors:
        raise RuntimeError("; ".join(errors))
    return clip


def _validate_raw_timing(raw: Path, style: StyleContract, duration: float):
    """Never hide a short/accelerated export by padding its final frame."""
    info = probe(raw)
    streams = [stream for stream in info.get("streams", ()) if stream.get("codec_type") == "video"]
    if not streams:
        raise RuntimeError("Revideo did not export a video stream")
    video = streams[0]
    actual_duration = float(video.get("duration", info.get("format", {}).get("duration", 0)))
    numerator, denominator = video.get("avg_frame_rate", "0/1").split("/")
    fps = float(numerator) / max(float(denominator), 1)
    if not math.isfinite(actual_duration) or abs(actual_duration - duration) > 1 / style.fps + .025 or abs(fps - style.fps) > .01:
        raise RuntimeError("Revideo exported the wrong timeline; refusing to pad it into a static scene")
