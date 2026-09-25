import ast
import json
import math
from types import SimpleNamespace

import pytest

from cinetra.contracts import StyleContract
from cinetra.lesson_motion import _layout_source, render_layout
from cinetra.media import probe


STYLE = StyleContract(width=640, height=360, fps=12)


def beat(layout="sequence", labels=("Sunlight", "Stored chemical energy")):
    return SimpleNamespace(layout=layout, labels=labels, heading="How energy changes")


def test_reviewed_labels_and_heading_are_only_literal_data():
    dangerous = '__import__("os").system("touch /tmp/injected")'
    example = beat(labels=(dangerous, "A quote: ' and a newline\nremain text"))
    example.heading = "Text, never code: </script>"
    source = _layout_source(example, STYLE, 2.5)
    tree = ast.parse(source)
    constants = {
        item.targets[0].id: ast.literal_eval(item.value)
        for item in tree.body if isinstance(item, ast.Assign)
    }
    assert constants["LABELS"] == example.labels
    assert constants["HEADING"] == example.heading
    assert constants["DURATION"] == 2.5
    assert not any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                   and item.func.id in ("eval", "exec", "__import__") for item in ast.walk(tree))
    assert _layout_source(example, STYLE, 2.5) == source


@pytest.mark.parametrize("duration", [1.99, 60.01, math.nan, math.inf, True])
def test_duration_is_rejected_instead_of_silently_clamped(duration):
    with pytest.raises(ValueError, match="durations"):
        _layout_source(beat(), STYLE, duration)


@pytest.mark.parametrize("labels", [("only one",), ("a", "b", "c", "d", "e"),
                                    (" ", "valid"), ("x" * 49, "valid")])
def test_labels_must_be_reviewed_bounded_content(labels):
    with pytest.raises(ValueError, match="reviewed labels"):
        _layout_source(beat(labels=labels), STYLE, 3)


def test_summary_is_not_forced_into_a_diagram(tmp_path):
    with pytest.raises(ValueError, match="summary renderer"):
        render_layout(beat("summary"), STYLE, 3, tmp_path / "unused")
    assert not (tmp_path / "unused").exists()


@pytest.mark.parametrize("layout,labels", [
    ("sequence", ("Light enters the leaf", "Energy becomes chemical energy",
                  "Sugars store that energy", "Growth uses stored energy")),
    ("cycle", ("Water evaporates", "Clouds form", "Rain falls", "Water collects")),
    ("comparison", ("Energy entering a system", "Energy leaving a system")),
])
def test_real_layout_has_visible_frames_safe_bounds_and_measured_duration(tmp_path, layout, labels):
    example = beat(layout, labels)
    clip = render_layout(example, STYLE, 2.5, tmp_path)
    assert clip.exists() and clip.stat().st_size > 1000
    assert json.loads((clip.parent / "bounds.json").read_text()) == []
    metadata = json.loads((clip.parent / "layout.json").read_text())
    assert metadata["labels"] == list(labels)
    assert metadata["renderer"] == "trusted_manim_layout"
    # 2.5 seconds is exactly 30 frames here. The raw timeline must already have
    # that duration; normalization must not hide accumulated play/wait rounding.
    raw_info = probe(clip.parent / "raw.mp4", isolated=True)
    assert float(raw_info["format"]["duration"]) == pytest.approx(2.5, abs=0.002)
    assert abs(float(probe(clip)["format"]["duration"]) - 2.5) < 0.15
    assert len(list(clip.parent.glob("frame-*.png"))) == 3


def test_render_never_bypasses_sandbox_on_failure(tmp_path, monkeypatch):
    from cinetra import lesson_motion

    def unavailable(work, style):
        raise RuntimeError("bubblewrap unavailable")
    monkeypatch.setattr(lesson_motion, "sandbox_render", unavailable)
    with pytest.raises(RuntimeError, match="bubblewrap unavailable"):
        render_layout(beat(), STYLE, 2, tmp_path)
