"""Execute the exact motion scaffold shown to code generation, without an API."""

import json
import textwrap

import pytest

from cinetra.contracts import StyleContract
from cinetra.manim_backend import PROMPT, sandbox_render
from cinetra.media import probe
from cinetra.visual_runtime import motion_report


def test_documented_generation_scaffold_animates_connected_geometry(tmp_path):
    scaffold = PROMPT.split("TIMELINE SCAFFOLD:\n", 1)[1].split("\nEND SCAFFOLD.", 1)[0]
    source = '''from manim import *
import math
import numpy as np
class GeneratedScene(Scene):
    def construct(self):
        scene_duration = 2.5
        anchor = np.array([-2.5, -1.4, 0.0])
        endpoint = np.array([-2.0, 0.0, 0.0])
        rod = Line(anchor, endpoint, color="#F3F7FF", stroke_width=4)
        body = Dot(endpoint, radius=.16, color="#55DDCC")
        self.add(rod, body)
        def update_geometry(alpha):
            position = np.array([-2 + 4 * alpha, math.sin(alpha * TAU) * 1.2, 0.0])
            rod.put_start_and_end_on(anchor, position)
            body.move_to(position)
            assert np.linalg.norm(rod.get_end() - body.get_center()) < 1e-6
'''
    source += textwrap.indent(scaffold, "        ") + "\n"
    (tmp_path / "scene.py").write_text(source, encoding="utf-8")
    raw = sandbox_render(tmp_path, StyleContract(width=640, height=360, fps=12))
    assert json.loads((tmp_path / "bounds.json").read_text()) == []
    assert float(probe(raw, isolated=True)["format"]["duration"]) == pytest.approx(2.5, abs=.002)
    assert motion_report(raw, 2.5)["changed_pairs"] >= 2
