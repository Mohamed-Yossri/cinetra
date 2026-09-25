"""Trusted, deterministic Manim layouts for explicitly reviewed lesson labels."""

import json
import math
from pathlib import Path
import tempfile

from .contracts import StyleContract
from .manim_backend import sandbox_render
from .media import normalize, probe, validate


_TEMPLATE = '''from manim import *
import math
import textwrap

class GeneratedScene(Scene):
    def construct(self):
        frame_width = config.frame_width
        margin = min(0.6, frame_width * 0.07)
        usable_width = frame_width - 2 * margin
        count = len(LABELS)

        def fitted_text(value, width, height, size):
            # Text is literal, never markup, Python or a LaTeX expression.
            columns = max(8, min(25, round(width * 7)))
            wrapped = "\\n".join(textwrap.wrap(
                value, width=columns, break_long_words=True,
                break_on_hyphens=False,
            ))
            obj = Text(wrapped, font=FONT, font_size=size, color=FOREGROUND,
                       line_spacing=0.7)
            if obj.width and obj.height:
                obj.scale(min(1, width / obj.width, height / obj.height))
            return obj

        heading = fitted_text(HEADING, usable_width, 0.8, 43).move_to(UP * 3.05)
        rule = Line(LEFT * usable_width / 2, RIGHT * usable_width / 2,
                    color=ACCENT, stroke_width=2).shift(UP * 2.4)
        self.add(rule)

        positions = []
        if LAYOUT == "sequence":
            if frame_width >= 8:
                gap = 0.7
                node_width = min(3.8, (usable_width - gap * (count - 1)) / count)
                node_height = 2.0
                positions = [RIGHT * (index - (count - 1) / 2) * (node_width + gap)
                             + DOWN * 0.45 for index in range(count)]
            else:
                node_width = usable_width * 0.88
                node_height = min(1.3, 4.8 / count - 0.35)
                positions = [UP * (1.6 - node_height / 2 - index * (node_height + 0.35))
                             for index in range(count)]
        elif LAYOUT == "comparison":
            columns = 2 if frame_width >= 6 else 1
            rows = math.ceil(count / columns)
            node_width = (usable_width - 0.5 * (columns - 1)) / columns
            node_height = min(1.8, 4.8 / rows - 0.35)
            for index in range(count):
                row, column = divmod(index, columns)
                row_count = min(columns, count - row * columns)
                x = (column - (row_count - 1) / 2) * (node_width + 0.5)
                y = 1.5 - node_height / 2 - row * (node_height + 0.35)
                positions.append(RIGHT * x + UP * y)
        else:
            node_width = min(3.1, usable_width * (0.32 if count > 2 else 0.35))
            node_height = 1.35
            radius_x = (usable_width - node_width) / 2 - margin * 0.2
            if count == 2:
                if frame_width >= 6:
                    positions = [LEFT * radius_x + DOWN * 0.45,
                                 RIGHT * radius_x + DOWN * 0.45]
                else:
                    node_width = usable_width * 0.66
                    positions = [UP * 1.0, DOWN * 1.8]
            else:
                for index in range(count):
                    angle = math.pi / 2 - index * 2 * math.pi / count
                    positions.append(RIGHT * radius_x * math.cos(angle)
                                     + UP * (1.8 * math.sin(angle) - 0.45))

        nodes = []
        for label, position in zip(LABELS, positions):
            box = RoundedRectangle(
                width=node_width, height=node_height,
                corner_radius=min(0.16, node_width / 8),
                color=ACCENT, stroke_width=2.5,
                fill_color=BACKGROUND, fill_opacity=1,
            ).move_to(position)
            text = fitted_text(label, node_width * 0.83, node_height * 0.74, 31)
            text.move_to(position)
            nodes.append(VGroup(box, text))

        def connection(first, second):
            delta = positions[second] - positions[first]
            dx, dy = abs(delta[0]), abs(delta[1])
            fraction = min(node_width / (2 * dx) if dx else float("inf"),
                           node_height / (2 * dy) if dy else float("inf"))
            start = positions[first] + delta * fraction
            end = positions[second] - delta * fraction
            return Arrow(start, end, buff=0.06, color=ACCENT, stroke_width=2.5,
                         max_tip_length_to_length_ratio=0.22)

        def return_connection(first, second, upper):
            # Two-node cycles need separate outbound/return paths. Straight
            # arrows in both directions would overlap and obscure their meaning.
            direction = UP if upper else DOWN
            if frame_width >= 6:
                start = positions[first] + direction * node_height / 2
                end = positions[second] + direction * node_height / 2
                elbow_a, elbow_b = start + direction * 0.6, end + direction * 0.6
            else:
                direction = RIGHT if upper else LEFT
                start = positions[first] + direction * node_width / 2
                end = positions[second] + direction * node_width / 2
                elbow_a = direction * usable_width * 0.47 + UP * start[1]
                elbow_b = direction * usable_width * 0.47 + UP * end[1]
            return VGroup(
                Line(start, elbow_a, color=ACCENT, stroke_width=2.5),
                Line(elbow_a, elbow_b, color=ACCENT, stroke_width=2.5),
                Arrow(elbow_b, end, buff=0, color=ACCENT, stroke_width=2.5,
                      max_tip_length_to_length_ratio=0.3),
            )

        links = []
        if LAYOUT == "sequence":
            links = [connection(index, index + 1) for index in range(count - 1)]
        elif LAYOUT == "cycle":
            links = ([return_connection(0, 1, True), return_connection(1, 0, False)]
                     if count == 2 else
                     [connection(index, (index + 1) % count) for index in range(count)])
        # Comparison deliberately has no arrows, ranking, values or invented
        # relationships. Only the approved labels appear.

        total_frames = round(DURATION * FPS)
        intro_frames = max(1, min(round(0.55 * FPS), round(total_frames * 0.12)))
        stage_frames = max(count, round(total_frames * 0.68))
        final_frames = total_frames - intro_frames - stage_frames
        # One Scene.play call gives the whole timeline one frame grid. Separate
        # play/wait calls each round their own duration and accumulate frames.
        timeline = [FadeIn(heading, shift=UP * 0.1, run_time=intro_frames / FPS)]
        for index, node in enumerate(nodes):
            frames = stage_frames // count + (index < stage_frames % count)
            fade_frames = max(1, min(frames, round(0.55 * FPS)))
            animations = [FadeIn(node, shift=UP * 0.12)]
            if index and LAYOUT in ("sequence", "cycle"):
                animations.append(Create(links[index - 1]))
            timeline.append(AnimationGroup(*animations, lag_ratio=0,
                                           run_time=fade_frames / FPS))
            if frames > fade_frames:
                timeline.append(Wait(run_time=(frames - fade_frames) / FPS))
        if LAYOUT == "cycle":
            close_frames = max(1, min(final_frames, round(0.5 * FPS)))
            timeline.append(Create(links[-1], run_time=close_frames / FPS))
            final_frames -= close_frames
        if final_frames:
            timeline.append(Wait(run_time=final_frames / FPS))
        self.play(Succession(*timeline), run_time=total_frames / FPS)
'''


def _layout_source(beat, style: StyleContract, duration: float) -> str:
    if (not isinstance(duration, (int, float)) or isinstance(duration, bool)
            or not math.isfinite(duration) or not 2 <= duration <= 60):
        raise ValueError("Motion layouts require measured durations from 2 to 60 seconds")
    layout = getattr(beat, "layout", "summary")
    if layout not in ("sequence", "comparison", "cycle"):
        raise ValueError("Use the summary renderer for summary layouts")
    labels = tuple(getattr(beat, "labels", ()))
    if not 2 <= len(labels) <= 4 or any(
        not isinstance(label, str) or not label.strip() or len(label) > 48
        for label in labels
    ):
        raise ValueError("Motion layouts require 2 to 4 reviewed labels of at most 48 characters")
    heading = beat.heading
    if not isinstance(heading, str) or not heading.strip() or len(heading) > 80:
        raise ValueError("Motion layouts require a reviewed heading of at most 80 characters")
    # All variable inputs enter as Python literals. The template itself is
    # repository-owned code, with no LLM calls or user-provided executable code.
    values = {
        "LAYOUT": layout, "LABELS": labels, "HEADING": heading,
        "DURATION": float(duration), "FPS": style.fps, "FONT": style.font,
        "FOREGROUND": style.foreground, "BACKGROUND": style.background,
        "ACCENT": style.accent,
    }
    return "".join(f"{name} = {value!r}\n" for name, value in values.items()) + _TEMPLATE


def render_layout(beat, style: StyleContract, duration: float, directory: Path) -> Path:
    """Render reviewed labels in a trusted layout, always inside bubblewrap.

    Invalid input or a render/validation failure raises for the caller to handle.
    Duration is never clamped. A fresh work directory isolates repeated attempts.
    """
    source = _layout_source(beat, style, duration)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="layout-", dir=directory))
    (work / "scene.py").write_text(source, encoding="utf-8")
    raw = sandbox_render(work, style)
    bounds = json.loads((work / "bounds.json").read_text(encoding="utf-8"))
    if bounds:
        raise RuntimeError("Motion layout exceeded frame bounds: " + "; ".join(bounds))
    raw_duration = float(probe(raw, isolated=True)["format"]["duration"])
    if abs(raw_duration - duration) > 1 / style.fps + 0.002:
        raise RuntimeError(f"Motion layout duration differs from narration: {raw_duration}s")
    clip = normalize(raw, work / "clip.mp4", style, duration, isolated=True)
    errors, _ = validate(clip, style, duration)
    if errors:
        raise RuntimeError("Motion layout validation failed: " + "; ".join(errors))
    (work / "layout.json").write_text(json.dumps({
        "layout": beat.layout, "labels": list(beat.labels), "heading": beat.heading,
        "duration": duration, "renderer": "trusted_manim_layout", "status": "ok",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return clip
