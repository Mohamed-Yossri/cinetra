import base64
from io import BytesIO
import json
import math
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

from cinetra.contracts import StyleContract
from cinetra.lesson_revideo import _asset_data, _motion_spec, render_motion
from cinetra.visual_plan import VisualPlan


STYLE = StyleContract(width=640, height=360, fps=12)


def beat(kind="network", labels=("Information", "Processing", "Result")):
    kwargs = {"image_prompt": "A flat illustration of a green leaf on a navy background"} if kind == "illustration" else {}
    return SimpleNamespace(heading="Following information", visual_plan=VisualPlan(
        kind=kind, labels=labels, asset_query="butterfly" if kind in {"image", "cutout"} else "",
        actions=("Reveal the reviewed elements", "Move through their relationships"), **kwargs))


@pytest.mark.parametrize("duration", [1.99, 60.01, math.nan, math.inf, True])
def test_motion_duration_is_rejected_before_starting_renderer(duration):
    with pytest.raises(ValueError, match="durations"):
        _motion_spec(beat(), STYLE, duration)


def test_motion_plan_remains_literal_data_not_code():
    hostile = '__import__("os").system("echo injected")'
    item = beat(labels=(hostile[:40], "</script><script>alert(1)</script>"))
    item.heading = "Quotes ' \" and script </script> remain text"
    result = json.loads(json.dumps(_motion_spec(item, STYLE, 2.5)))
    assert result["visual_plan"]["labels"] == list(item.visual_plan.labels)
    assert result["scene"]["title"] == item.heading
    assert "asset" not in result


@pytest.mark.parametrize("kind", ["image", "illustration", "cutout"])
def test_image_recipe_never_silently_replaces_missing_asset(kind, tmp_path):
    target = tmp_path / "untouched"
    with pytest.raises(ValueError, match="real local asset"):
        render_motion(beat(kind), STYLE, 3, target)
    assert not target.exists()


def test_structured_motion_needs_reviewed_labels():
    with pytest.raises(ValueError, match="approved labels"):
        _motion_spec(beat(labels=("Only one",)), STYLE, 3)


def test_other_backend_plan_is_not_reinterpreted():
    with pytest.raises(ValueError, match="another renderer"):
        _motion_spec(beat("scatter"), STYLE, 3)


def test_local_image_is_reencoded_and_bounded_not_a_remote_url(tmp_path):
    source = tmp_path / "picture.jpg"
    Image.new("RGB", (100, 80), "red").save(source)
    payload = _motion_spec(beat("image"), STYLE, 3, source)["asset"]
    assert payload["src"].startswith("data:image/png;base64,")
    with Image.open(BytesIO(base64.b64decode(payload["src"].split(",", 1)[1]))) as result:
        assert result.format == "PNG"
        assert result.size == (100, 80)
    assert payload["width"] == 100
    with pytest.raises(ValueError, match="local Path"):
        _motion_spec(beat("image"), STYLE, 3, "https://untrusted.test/picture.jpg")


def test_generated_illustration_keeps_reviewed_prompt_and_embeds_only_real_asset(tmp_path):
    source = tmp_path / "generated.png"
    Image.new("RGB", (100, 80), "green").save(source)
    payload = _motion_spec(beat("illustration"), STYLE, 3, source)
    assert payload["visual_plan"]["kind"] == "illustration"
    assert payload["visual_plan"]["image_prompt"] == beat("illustration").visual_plan.image_prompt
    assert payload["asset"]["src"].startswith("data:image/png;base64,")


def test_cutout_requires_real_transparency_and_trims_padding(tmp_path):
    source = tmp_path / "object.png"
    Image.new("RGB", (100, 80), "red").save(source)
    with pytest.raises(ValueError, match="transparent asset"):
        _motion_spec(beat("cutout"), STYLE, 3, source)
    picture = Image.new("RGBA", (100, 80))
    picture.paste((255, 100, 0, 255), (20, 10, 70, 65))
    picture.save(source)
    payload = _motion_spec(beat("cutout"), STYLE, 3, source)["asset"]
    assert (payload["width"], payload["height"]) == (50, 55)


def test_browser_never_receives_svg_or_oversized_file(tmp_path, monkeypatch):
    from cinetra import lesson_revideo
    source = tmp_path / "image.png"
    Image.new("RGB", (100, 80), "red").save(source)
    monkeypatch.setattr(lesson_revideo, "MAX_ASSET_BYTES", 20)
    with pytest.raises(ValueError, match="bounded regular"):
        _asset_data(source, cutout=False, style=STYLE)


def test_render_uses_only_trusted_project_and_scrubbed_environment(tmp_path, monkeypatch):
    from cinetra import lesson_revideo
    project = tmp_path / "revideo"
    (project / "node_modules").mkdir(parents=True)
    monkeypatch.setattr(lesson_revideo, "__file__", str(tmp_path / "src" / "cinetra" / "lesson_revideo.py"))
    monkeypatch.setattr(lesson_revideo, "_node_executable", lambda: Path("/usr/local/bin/node"))
    monkeypatch.setenv("NVIDIA_KEY", "must-not-reach-renderer")
    captured = {}

    def launch(args, **kwargs):
        captured.update(args=args, **kwargs)
        (Path(args[-1]) / "raw.mp4").write_bytes(b"fake")

    monkeypatch.setattr(lesson_revideo, "run_logged", launch)
    monkeypatch.setattr(lesson_revideo, "normalize", lambda source, dest, style, duration: dest)
    monkeypatch.setattr(lesson_revideo, "validate", lambda *args: ([], []))
    monkeypatch.setattr(lesson_revideo, "_validate_raw_timing", lambda *args: None)
    result = render_motion(beat(), STYLE, 3, tmp_path / "output")
    assert result.name == "clip.mp4"
    assert captured["args"][:2] == ["/usr/local/bin/node", "render.mjs"]
    assert captured["cwd"] == project
    assert "NVIDIA_KEY" not in captured["env"]
    assert captured["env"]["DISABLE_TELEMETRY"] == "true"
    assert json.loads((result.parent / "motion-spec.json").read_text())["visual_plan"]["kind"] == "network"
    assert json.loads((result.parent / "motion-report.json").read_text())["errors"] == []


def test_node_discovery_handles_service_shell_without_nvm_path(tmp_path, monkeypatch):
    from cinetra import lesson_revideo
    installed = tmp_path / ".nvm" / "versions" / "node" / "v22.0.0" / "bin" / "node"
    installed.parent.mkdir(parents=True)
    installed.write_text("#!/bin/sh\nexit 0\n")
    installed.chmod(0o755)
    monkeypatch.setattr(lesson_revideo.shutil, "which", lambda executable: None)
    monkeypatch.setattr(lesson_revideo.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(lesson_revideo, "__file__", str(tmp_path / "src" / "cinetra" / "lesson_revideo.py"))
    assert lesson_revideo._node_executable() == installed.resolve()


@pytest.mark.parametrize("duration,fps", [(1.033333, "30/1"), (2.5, "30/1"), (1.033333, "12/1")])
def test_short_or_accelerated_raw_export_is_rejected_before_padding(monkeypatch, duration, fps):
    from cinetra import lesson_revideo
    monkeypatch.setattr(lesson_revideo, "probe", lambda _: {"streams": [{
        "codec_type": "video", "duration": str(duration), "avg_frame_rate": fps}]})
    with pytest.raises(RuntimeError, match="refusing to pad"):
        lesson_revideo._validate_raw_timing(Path("raw.mp4"), STYLE, 2.5)


def test_motion_asset_symlink_is_rejected(tmp_path):
    source = tmp_path / "image.png"
    Image.new("RGB", (20, 20), "red").save(source)
    link = tmp_path / "linked.png"
    link.symlink_to(source)
    with pytest.raises(ValueError, match="bounded regular"):
        _asset_data(link, cutout=False, style=STYLE)


@pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "revideo/node_modules").is_dir(),
                    reason="Real Revideo checks run on the installed Lightning renderer")
def test_real_revideo_keeps_requested_frame_clock_and_motion_through_narration(tmp_path):
    from cinetra.media import probe
    from cinetra.visual_runtime import motion_report
    clip = render_motion(beat(), STYLE, 2.5, tmp_path)
    raw = probe(tmp_path / "raw.mp4")
    video = next(stream for stream in raw["streams"] if stream["codec_type"] == "video")
    assert video["avg_frame_rate"] == "12/1"
    assert float(video["duration"]) == pytest.approx(2.5, abs=1 / 12 + .01)
    assert motion_report(clip, 2.5)["changed_pairs"] >= 2
