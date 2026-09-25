import ast
import json
import math
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from cinetra.concept_motion import _concept_source, render_concept
from cinetra.contracts import StyleContract
from cinetra.media import probe
from cinetra.visual_plan import VisualPlan


STYLE = StyleContract(width=640, height=360, fps=12)


def beat(kind="scatter", **values):
    return SimpleNamespace(
        heading="Show the mechanism",
        visual_plan=VisualPlan(kind=kind, actions=("Introduce the examples", "Show the mechanism"), **values),
    )


def literals(source):
    return {item.targets[0].id: ast.literal_eval(item.value)
            for item in ast.parse(source).body if isinstance(item, ast.Assign)}


def test_approved_text_and_coordinates_are_only_literal_data():
    injection = '__import__("os").system("exit")'
    example = beat(labels=(injection, "A quote: ' and newline\nremain text"),
                   points=((-1, -.3, 0), (.4, 1, 1)))
    example.heading = "</script> is just a heading"
    source = _concept_source(example, STYLE, 2.5)
    values = literals(source)
    assert values["LABELS"] == list(example.visual_plan.labels)
    assert values["POINTS"] == list(example.visual_plan.points)
    assert values["HEADING"] == example.heading
    assert values["DURATION"] == 2.5
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and node.func.id in ("eval", "exec", "__import__")
                   for node in ast.walk(ast.parse(source)))
    assert source == _concept_source(example, STYLE, 2.5)


@pytest.mark.parametrize("duration", [1.99, 60.01, math.nan, math.inf, True, "3"])
def test_measured_duration_is_rejected_instead_of_clamped(duration):
    with pytest.raises(ValueError, match="durations"):
        _concept_source(beat(), STYLE, duration)


@pytest.mark.parametrize("overrides", [
    {"points": ((math.nan, 0, 0),)}, {"points": ((1.01, 0, 0),)},
    {"values": (1, math.inf)}, {"illustrative": False},
])
def test_nonfinite_or_nonillustrative_data_cannot_bypass_validation(overrides):
    malformed = beat()
    malformed.visual_plan = malformed.visual_plan.model_copy(update=overrides)
    with pytest.raises(ValueError):
        _concept_source(malformed, STYLE, 3)


def test_bars_require_the_approved_values_and_matching_labels():
    example = beat("bars", labels=("First", "Second", "Third"), values=(0, 20.5, 1_000_000))
    values = literals(_concept_source(example, STYLE, 3))
    assert values["VALUES"] == [0, 20.5, 1_000_000]
    example.visual_plan = example.visual_plan.model_copy(update={"labels": ("One",)})
    with pytest.raises(ValueError, match="matching labels"):
        _concept_source(example, STYLE, 3)


def test_nonmath_route_is_not_silently_replaced(tmp_path):
    with pytest.raises(ValueError, match="approved non-mathematical renderer"):
        render_concept(beat("network"), STYLE, 3, tmp_path / "unused")
    assert not (tmp_path / "unused").exists()


def test_concept_renderer_never_bypasses_sandbox(tmp_path, monkeypatch):
    from cinetra import concept_motion

    def unavailable(work, style):
        raise RuntimeError("bubblewrap unavailable")
    monkeypatch.setattr(concept_motion, "sandbox_render", unavailable)
    with pytest.raises(RuntimeError, match="bubblewrap unavailable"):
        render_concept(beat(), STYLE, 3, tmp_path)


@pytest.mark.parametrize("kind,focus,values", [
    ("scatter", "margin", {}),
    ("feature_space", "transform", {}),
    ("bars", "compare", {"labels": ("First", "Second", "Third"), "values": (12, 7, 19)}),
    ("orbit", "flow", {}),
    ("wave", "flow", {}),
])
def test_real_concepts_have_safe_bounds_visible_change_and_measured_timing(tmp_path, kind, focus, values):
    example = beat(kind, focus=focus, **values)
    clip = render_concept(example, STYLE, 2.5, tmp_path)
    assert clip.exists() and clip.stat().st_size > 1000
    assert json.loads((clip.parent / "bounds.json").read_text()) == []
    metadata = json.loads((clip.parent / "concept.json").read_text())
    assert metadata["kind"] == kind
    assert metadata["illustrative"] is True
    assert metadata["renderer"] == "trusted_manim_concept"
    assert float(probe(clip.parent / "raw.mp4", isolated=True)["format"]["duration"]) == pytest.approx(2.5, abs=.002)
    frames = [np.asarray(Image.open(path).convert("RGB"), dtype=float)
              for path in sorted(clip.parent.glob("frame-*.png"))]
    assert len(frames) == 3
    # Ignore headings/footers: explanatory content itself must visibly change.
    crops = [frame[75:285, 45:595] for frame in frames]
    differences = [np.max(abs(second - first), axis=2) > 30
                   for first, second in zip(crops, crops[1:])]
    assert min(change.mean() for change in differences) > .007
    if kind == "scatter":
        # A support-vector outline must not hide the point's class color. This
        # approved default example is at (-.25, -.34) in normalized coordinates.
        pixel = np.median(frames[-1][207:210, 263:266], axis=(0, 1))
        assert pixel[0] > pixel[1] * 1.4 and pixel[0] > pixel[2] * 1.4
    if kind == "bars":
        # Highlighting a comparison preserves the actual second bar's blue fill.
        pixel = np.median(frames[-1][236:240, 318:322], axis=(0, 1))
        assert pixel[2] > pixel[0] * 1.4


def test_real_feature_mapping_keeps_explicit_corner_points_in_frame(tmp_path):
    example = beat("feature_space", focus="transform",
                   points=((-1, -1, 0), (-1, 1, 0), (1, -1, 1), (1, 1, 1)))
    clip = render_concept(example, STYLE, 2.5, tmp_path)
    assert json.loads((clip.parent / "bounds.json").read_text()) == []


def test_real_zero_valued_chart_and_long_labels_do_not_disappear(tmp_path):
    example = beat("bars", labels=("A comparatively long category label", "A second long category label"), values=(0, 0))
    clip = render_concept(example, STYLE, 2.5, tmp_path)
    assert json.loads((clip.parent / "bounds.json").read_text()) == []
