"""Trusted, illustrative mathematical mechanisms on a narration-sized timeline.

Only validated literal data enters these repository-owned Manim recipes. They
are deliberately not generated Python and do not claim to fit a statistical
model, measure a physical system, or prove a mathematical statement.
"""

import json
import math
from pathlib import Path
import tempfile

from .contracts import StyleContract
from .manim_backend import sandbox_render
from .media import normalize, probe, validate
from .visual_plan import MATH_VISUALS, VisualPlan


_TEMPLATE = r'''from manim import *
import math
import numpy as np

RED_CLASS = "#FF7B83"
BLUE_CLASS = "#68B6FF"
GOLD = "#FFD786"

def ramp(value, start, end):
    return min(1.0, max(0.0, (value - start) / (end - start)))

def eased(value):
    return value * value * (3 - 2 * value)

class GeneratedScene(Scene):
    def construct(self):
        self.half_width = config.frame_width / 2
        self.plot_width = min(5.5, self.half_width - 0.7)
        self.fg = FOREGROUND
        self.accent = ACCENT
        self.font = FONT
        self.everything = VGroup()
        heading = self.text(HEADING, 35, config.frame_width - 1.2)
        heading.move_to(UP * 3.4)
        self.add(heading)
        note = self.text("ILLUSTRATIVE EXAMPLE", 15, 5, color=ACCENT)
        note.move_to(DOWN * 3.65)
        self.add(note)
        if KIND == "scatter":
            self.scatter()
        elif KIND == "feature_space":
            self.feature_space()
        elif KIND == "bars":
            self.bars()
        elif KIND == "orbit":
            self.orbit()
        elif KIND == "wave":
            self.wave()

    def text(self, value, size=24, width=8, color=None):
        result = Text(str(value), font=self.font, font_size=size,
                      color=color or self.fg, disable_ligatures=True)
        if result.width:
            result.scale(min(1, width / result.width))
        if result.height > 0.65:
            result.scale_to_fit_height(0.65)
        return result

    def add_legend(self, labels, colors=None):
        labels = list(labels)
        if not labels:
            return
        span = config.frame_width - 1.4
        cell = span / len(labels)
        group = VGroup()
        for index, label in enumerate(labels):
            color = colors[index] if colors and index < len(colors) else self.accent
            item = self.text(label, 21, cell - 0.28, color=color)
            item.move_to(RIGHT * ((index + 0.5) * cell - span / 2) + UP * 2.76)
            group.add(item)
        self.add(group)

    def statuses(self, messages):
        group = VGroup(*[self.text(message, 24, config.frame_width - 1.4)
                         .move_to(DOWN * 3.05).set_opacity(0)
                         for message in messages])
        self.add(group)
        return group

    def status(self, group, index):
        for number, item in enumerate(group):
            item.set_opacity(1 if number == index else 0)

    def timeline(self, updater):
        # A single play gives the entire mechanism exactly one frame clock.
        # Mark every affected object as animated. An updater attached to an
        # animated ValueTracker is suspended by Manim, and an unrelated updater
        # can leave these objects in its cached static background.
        content = VGroup(*self.mobjects)
        self.remove(*self.mobjects)
        self.add(content)
        updater(0)
        self.play(UpdateFromAlphaFunc(content, lambda group, alpha: updater(alpha)),
                  run_time=DURATION, rate_func=linear)
        updater(1)

    def scatter(self):
        labels = LABELS[:2] or ["Group A", "Group B"]
        self.add_legend(labels, [RED_CLASS, BLUE_CLASS])
        wx, hy = self.plot_width, 2.05
        box = Rectangle(width=wx * 2, height=hy * 2, stroke_color=self.fg,
                        stroke_opacity=0.20, stroke_width=1.2)
        grid = VGroup(*[Line([x, -hy, 0], [x, hy, 0], stroke_width=0.65,
                             stroke_opacity=0.12, color=self.fg)
                        for x in np.linspace(-wx, wx, 9)],
                      *[Line([-wx, y, 0], [wx, y, 0], stroke_width=0.65,
                             stroke_opacity=0.12, color=self.fg)
                        for y in np.linspace(-hy, hy, 5)])
        self.add(grid, box)
        raw = POINTS or [(-.82, -.45, 0), (-.73, .55, 0), (-.58, -.72, 0),
                        (-.55, .10, 0), (-.42, .72, 0), (-.25, -.34, 0),
                        (.25, .34, 1), (.42, -.72, 1), (.55, -.10, 1),
                        (.58, .72, 1), (.73, -.55, 1), (.82, .45, 1)]
        coordinates = np.array([[x * wx * .90, y * hy * .90, 0] for x, y, _ in raw])
        classes = np.array([category for _, _, category in raw])
        centers = [coordinates[classes == number].mean(axis=0)
                   if np.any(classes == number) else np.array([(-1 if number == 0 else 1) * wx / 2, 0, 0])
                   for number in (0, 1)]
        direction = centers[1] - centers[0]
        normal = direction / np.linalg.norm(direction) if np.linalg.norm(direction) > .00001 else np.array([1., 0., 0.])
        # Search directions on this two-dimensional illustrative dataset. This
        # avoids drawing a centroid bisector as though it were a widest margin.
        # The finite angular sweep is an illustration, not an SVM optimizer.
        if np.any(classes == 0) and np.any(classes == 1):
            best_gap = -float("inf")
            for angle in np.linspace(0, 2 * math.pi, 720, endpoint=False):
                candidate_normal = np.array([math.cos(angle), math.sin(angle), 0])
                trial = coordinates @ candidate_normal
                gap = min(trial[classes == 1]) - max(trial[classes == 0])
                if gap > best_gap:
                    best_gap, normal = gap, candidate_normal
        projected = coordinates @ normal
        lower = max(projected[classes == 0]) if np.any(classes == 0) else -.4
        upper = min(projected[classes == 1]) if np.any(classes == 1) else .4
        offset = (lower + upper) / 2
        margin = max(0, (upper - lower) / 2)
        colors = [RED_CLASS if category == 0 else BLUE_CLASS for category in classes]
        dots = VGroup(*[Dot(position, radius=.085, color=color).set_opacity(0)
                        for position, color in zip(coordinates, colors)])
        rings = VGroup(*[Circle(radius=.19, color=GOLD, stroke_width=2.2)
                         .move_to(position).set_opacity(0) for position in coordinates])
        self.add(dots)

        def endpoints(vector, distance):
            found = []
            for x in (-wx, wx):
                if abs(vector[1]) > .000001:
                    y = (distance - vector[0] * x) / vector[1]
                    if -hy <= y <= hy:
                        found.append(np.array([x, y, 0]))
            for y in (-hy, hy):
                if abs(vector[0]) > .000001:
                    x = (distance - vector[1] * y) / vector[0]
                    if -wx <= x <= wx:
                        found.append(np.array([x, y, 0]))
            found.sort(key=lambda point: point @ np.array([-vector[1], vector[0], 0]))
            return (found[0], found[-1]) if len(found) >= 2 else (np.array([0, -hy, 0]), np.array([0, hy, 0]))

        start, end = endpoints(normal, offset)
        boundary = Line(start, end, color=self.fg, stroke_width=3.5).set_opacity(0)
        margins = VGroup(*[DashedLine(start, end, color=GOLD, stroke_width=2,
                                     dash_length=.13).set_opacity(0) for _ in (0, 1)])
        strip = Polygon(start, end, end + RIGHT * .001, start + RIGHT * .001,
                        stroke_width=0, fill_color=GOLD, fill_opacity=0)
        self.add(strip, margins, boundary, rings)
        # A new point is not part of the original dataset used for the margin.
        candidate_position = normal * (offset + max(.4, margin * 1.8))
        candidate_position += np.array([-normal[1], normal[0], 0]) * -.85
        candidate_position[0] = np.clip(candidate_position[0], -wx + .35, wx - .35)
        candidate_position[1] = np.clip(candidate_position[1], -hy + .35, hy - .35)
        candidate = Dot(radius=.125, color=self.fg).set_opacity(0)
        candidate_ring = Circle(radius=.25, stroke_width=2, color=self.fg).set_opacity(0)
        self.add(candidate, candidate_ring)
        messages = self.statuses(["Each point is one example", "Compare possible separating boundaries",
                                 "Closest examples define this margin" if margin > 0 else "These groups overlap in this projection",
                                 "Place a new example on one side"])
        self.add(self.text(LABELS[2] if len(LABELS) > 2 else "Feature 1", 17, 3)
                 .move_to([wx - 1.2, -2.4, 0]))
        if len(LABELS) > 3:
            self.add(self.text(LABELS[3], 17, 3).move_to([-wx + 1.2, -2.4, 0]))
        if len(LABELS) > 4:
            self.add(self.text("  /  ".join(LABELS[4:]), 15, 7).move_to(UP * 2.34))
        boundary_end = .44 if FOCUS in ("margin", "classify") else .61
        margin_end = .69 if FOCUS == "classify" else .84

        def update(t):
            for index, dot in enumerate(dots):
                amount = ramp(t, index / max(1, len(dots)) * .20, index / max(1, len(dots)) * .20 + .06)
                dot.set_opacity(amount)
            movement = eased(ramp(t, .19, boundary_end))
            angle = (1 - movement) * .48
            rotated = np.array([normal[0] * math.cos(angle) - normal[1] * math.sin(angle),
                                normal[0] * math.sin(angle) + normal[1] * math.cos(angle), 0])
            distance = offset + (1 - movement) * .65
            boundary.put_start_and_end_on(*endpoints(rotated, distance))
            boundary.set_opacity(ramp(t, .18, .23))
            opening = eased(ramp(t, boundary_end, margin_end))
            if margin > .001:
                left = endpoints(normal, offset - margin * opening)
                right = endpoints(normal, offset + margin * opening)
                for edge, points in zip(margins, (left, right)):
                    edge.become(DashedLine(*points, color=GOLD, stroke_width=2, dash_length=.13))
                    edge.set_opacity(opening)
                strip.set_points_as_corners([left[0], left[1], right[1], right[0], left[0]])
                strip.set_fill(GOLD, opacity=.09 * opening)
                for index, ring in enumerate(rings):
                    supported = abs(abs(projected[index] - offset) - margin) < .035
                    ring.set_stroke(opacity=opening if supported else 0)
            test = eased(ramp(t, margin_end, 1))
            position = candidate_position + UP * (1 - test) * .50
            candidate.move_to(position).set_opacity(test)
            candidate.set_color(interpolate_color(ManimColor(self.fg), ManimColor(BLUE_CLASS if candidate_position @ normal >= offset else RED_CLASS), test))
            candidate_ring.move_to(position).set_stroke(opacity=test)
            self.status(messages, 0 if t < .20 else 1 if t < boundary_end else 2 if t < margin_end else 3)
        self.timeline(update)

    def feature_space(self):
        self.add_legend(LABELS[:2] or ["Inner group", "Outer group"], [RED_CLASS, BLUE_CLASS])
        raw = POINTS or [(math.cos(angle) * radius, math.sin(angle) * radius, group)
                        for group, radius, count in ((0, .25, 9), (1, .80, 15))
                        for angle in np.linspace(0, 2 * math.pi, count, endpoint=False)]
        wx = min(3.15, self.plot_width * .62)
        scale = min(1, self.plot_width / 5.5)
        height_scale = 2.6 / max(.8, max(x*x + y*y for x, y, _ in raw))
        def mapped(x, y, z, progress):
            # Orthographic projection of (x, y, x^2+y^2), continuously rotated
            # from the original two-dimensional input plane.
            planar = np.array([x * wx, y * 1.95, 0])
            lifted = np.array([(x * 3.0 - y * 1.7) * scale,
                               (-x * .35 - y * .35 + z * height_scale - 1.15), 0])
            return planar * (1 - progress) + lifted * progress
        axes = VGroup(*[Line(LEFT * .01, RIGHT * .01, stroke_width=1.5,
                             color=self.fg, stroke_opacity=.5) for _ in range(3)])
        stems = VGroup(*[Line(LEFT * .001, RIGHT * .001, stroke_width=1,
                              color=RED_CLASS if group == 0 else BLUE_CLASS,
                              stroke_opacity=.30) for _, _, group in raw])
        dots = VGroup(*[Dot(radius=.076, color=RED_CLASS if group == 0 else BLUE_CLASS)
                        .set_opacity(0) for _, _, group in raw])
        plane = Polygon([-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0],
                        stroke_color=GOLD, stroke_width=1.5, fill_color=GOLD, fill_opacity=0)
        circles = VGroup(*[Circle(radius=radius * wx, color=color, stroke_opacity=.25,
                                  stroke_width=1).stretch_to_fit_height(radius * 3.9)
                          for radius, color in ((.25, RED_CLASS), (.8, BLUE_CLASS))])
        self.add(circles, plane, axes, stems, dots)
        rule = self.text("Lift each point: new height = x² + y²", 23, config.frame_width - 2, color=GOLD)
        rule.move_to(DOWN * 2.48)
        self.add(rule)
        if len(LABELS) > 2:
            self.add(self.text("  /  ".join(LABELS[2:]), 16, config.frame_width - 2).move_to(UP * 2.32))
        messages = self.statuses(["Compare two groups in the input plane" if POINTS else "One straight line cannot split these concentric groups",
                                 "Keep x and y; add a height based on distance",
                                 "A plane can separate this illustrative lifted example"])
        # A threshold is derived from explicit supplied radii when disjoint;
        # the default concentric data cleanly separates. Overlap is called out.
        radii = [[x*x + y*y for x, y, group in raw if group == category] for category in (0, 1)]
        separable = bool(radii[0] and radii[1]) and (max(radii[0]) < min(radii[1]) or max(radii[1]) < min(radii[0]))
        threshold = ((max(radii[0]) + min(radii[1])) / 2 if separable and max(radii[0]) < min(radii[1])
                     else (max(radii[1]) + min(radii[0])) / 2 if separable else .35)
        if not separable:
            replacement = self.text("This mapping alone does not separate these groups", 24, config.frame_width - 1.4)
            replacement.move_to(DOWN * 3.05).set_opacity(0)
            self.remove(messages)
            messages = VGroup(messages[0], messages[1], replacement)
            self.add(messages)
        lift_start = .14 if FOCUS == "transform" else .24
        def update(t):
            lift = eased(ramp(t, lift_start, .79))
            for index, ((x, y, group), dot, stem) in enumerate(zip(raw, dots, stems)):
                height = x*x + y*y
                position = mapped(x, y, height, lift)
                base = mapped(x, y, 0, lift)
                dot.move_to(position).set_opacity(ramp(t, index / len(raw) * .16, index / len(raw) * .16 + .06))
                # Avoid a zero-length Line during the first frame.
                stem.put_start_and_end_on(base, position + UP * .0001).set_opacity(lift * .35)
            for circle in circles:
                circle.set_stroke(opacity=(1 - lift) * .30)
            origin = mapped(0, 0, 0, lift)
            for axis, endpoint in zip(axes, (mapped(1.1, 0, 0, lift), mapped(0, 1.1, 0, lift), mapped(0, 0, 1.05, lift))):
                axis.put_start_and_end_on(origin, endpoint + UP * .0001)
            axes[2].set_opacity(lift)
            amount = eased(ramp(t, .70, 1))
            spread = .15 + .85 * amount
            corners = [mapped(x * spread, y * spread, threshold, lift)
                       for x, y in ((-.95, -.95), (.95, -.95), (.95, .95), (-.95, .95))]
            plane.set_points_as_corners(corners + [corners[0]])
            plane.set_stroke(GOLD, opacity=amount * .65)
            plane.set_fill(GOLD, opacity=amount * (.13 if separable else .05))
            self.status(messages, 0 if t < lift_start else 1 if t < .74 else 2)
        self.timeline(update)

    def bars(self):
        count = len(VALUES)
        wx = self.plot_width
        maximum = max(VALUES) or 1
        baseline = -1.95
        span = wx * 1.82
        cell = span / count
        width = min(.95, cell * .58)
        baseline_line = Line([-wx, baseline, 0], [wx, baseline, 0], color=self.fg, stroke_opacity=.45)
        self.add(baseline_line)
        guides = VGroup(*[Line([-wx, baseline + step * .92, 0], [wx, baseline + step * .92, 0],
                              color=self.fg, stroke_opacity=.12, stroke_width=1) for step in range(1, 5)])
        self.add(guides)
        bars, numbers = VGroup(), VGroup()
        positions = []
        for index, (value, label) in enumerate(zip(VALUES, LABELS)):
            x = (index + .5) * cell - span / 2
            positions.append(x)
            bar = Rectangle(width=width, height=.001, fill_color=BLUE_CLASS if index % 2 else self.accent,
                            fill_opacity=.9, stroke_width=0).move_to([x, baseline, 0])
            bars.add(bar)
            number = self.text(f"{value:,.6g}", 27, cell - .12, color=GOLD).move_to([x, baseline + .25, 0])
            numbers.add(number)
            text = self.text(label, 22, cell - .12).move_to([x, -2.38, 0])
            self.add(text)
        self.add(bars, numbers)
        highlight = SurroundingRectangle(bars[0], color=GOLD, buff=.08, stroke_width=2).set_opacity(0)
        self.add(highlight)
        messages = self.statuses(["Build the values on one shared scale", "Compare their heights and exact values"])
        def update(t):
            for index, (value, bar, number) in enumerate(zip(VALUES, bars, numbers)):
                start = index / count * .44
                amount = eased(ramp(t, start, start + .42))
                height = max(.003, value / maximum * 3.65 * amount)
                bar.stretch_to_fit_height(height).move_to([positions[index], baseline + height / 2, 0])
                number.move_to([positions[index], baseline + height + .27, 0]).set_opacity(amount)
            selected = min(count - 1, int(ramp(t, .68, 1.001) * count))
            highlight.become(SurroundingRectangle(bars[selected], color=GOLD, buff=.075, stroke_width=2))
            highlight.set_stroke(opacity=ramp(t, .68, .73))
            self.status(messages, 0 if t < .68 else 1)
        self.timeline(update)

    def orbit(self):
        self.add_legend(LABELS or ["Central body", "Moving body", "Inward acceleration"])
        radius = min(2.05, self.plot_width * .57)
        center = np.array([-.8 if self.plot_width > 3 else 0, 0, 0])
        path = Circle(radius=radius, color=self.fg, stroke_width=1.5, stroke_opacity=.25).move_to(center)
        sun = Dot(center, radius=.35, color=GOLD)
        halo = Circle(radius=.48, color=GOLD, stroke_width=1, stroke_opacity=.2).move_to(center)
        body = Dot(radius=.13, color=BLUE_CLASS)
        inward = Arrow(RIGHT, LEFT, color=self.accent, buff=0, stroke_width=4,
                       max_tip_length_to_length_ratio=.25)
        tangent = Arrow(LEFT, RIGHT, color=BLUE_CLASS, buff=0, stroke_width=3,
                        max_tip_length_to_length_ratio=.25)
        trail = VMobject(color=BLUE_CLASS, stroke_width=5, stroke_opacity=.32)
        self.add(path, trail, halo, sun, body, inward, tangent)
        messages = self.statuses(["The body's position changes continuously", "Velocity follows the tangent; acceleration points inward"])
        self.add(self.text("Circular motion, not to scale", 20, config.frame_width - 2).move_to(DOWN * 2.48))
        turns = 1.1 if FOCUS == "overview" else 1.6
        def update(t):
            angle = -.45 + t * turns * 2 * math.pi
            radial = np.array([math.cos(angle), math.sin(angle), 0])
            position = center + radius * radial
            body.move_to(position)
            inward.put_start_and_end_on(position - radial * .18, position - radial * .98)
            tangent.put_start_and_end_on(position + radial * .16, position + radial * .16 + np.array([-radial[1], radial[0], 0]) * .78)
            inward.set_opacity(ramp(t, .18, .32))
            tangent.set_opacity(ramp(t, .38, .53))
            points = [center + radius * np.array([math.cos(a), math.sin(a), 0])
                      for a in np.linspace(angle - min(t * turns * 2 * math.pi, 1.2), angle, 35)]
            trail.set_points_as_corners(points)
            self.status(messages, 0 if t < .38 else 1)
        self.timeline(update)

    def wave(self):
        self.add_legend(LABELS or ["Traveling wave", "One medium particle"], [BLUE_CLASS, GOLD])
        wx = self.plot_width
        baseline = Line([-wx, 0, 0], [wx, 0, 0], color=self.fg, stroke_width=1, stroke_opacity=.22)
        guide = DashedLine([0, -1.55, 0], [0, 1.55, 0], color=GOLD, stroke_opacity=.35, dash_length=.12)
        curve = VMobject(color=BLUE_CLASS, stroke_width=4)
        positions = np.linspace(-wx, wx, 35)
        particles = VGroup(*[Dot(radius=.043, color=self.fg) for _ in positions])
        marker = Dot(radius=.105, color=GOLD)
        direction = Arrow([-wx + .4, 1.92, 0], [-wx + 2.2, 1.92, 0], color=BLUE_CLASS, buff=0, stroke_width=3)
        direction_text = self.text("Energy travels", 21, 3, color=BLUE_CLASS).move_to([-wx + 1.5, 2.30, 0])
        self.add(baseline, guide, curve, particles, marker, direction, direction_text)
        self.add(self.text("Particles oscillate around fixed positions", 22, config.frame_width - 1.5, color=GOLD)
                 .move_to(DOWN * 2.4))
        messages = self.statuses(["Follow the moving crests", "The highlighted particle moves up and down"])
        sample_x = np.linspace(-wx, wx, 130)
        cycles = max(1.25, min(4.5, DURATION / 4))
        def update(t):
            phase = t * 2 * math.pi * cycles
            amplitude = .2 + .9 * eased(ramp(t, 0, .24))
            height = lambda x: amplitude * math.sin(x * 1.4 - phase)
            curve.set_points_as_corners([np.array([x, height(x), 0]) for x in sample_x])
            for particle, x in zip(particles, positions):
                particle.move_to([x, height(x), 0])
            marker.move_to([0, height(0), 0])
            guide.set_opacity(ramp(t, .24, .40) * .4)
            self.status(messages, 0 if t < .38 else 1)
        self.timeline(update)
'''


def _concept_source(beat, style: StyleContract, duration: float) -> str:
    if (not isinstance(duration, (int, float)) or isinstance(duration, bool)
            or not math.isfinite(duration) or not 2 <= duration <= 60):
        raise ValueError("Concept animation requires measured durations from 2 to 60 seconds")
    visual = getattr(beat, "visual_plan", None)
    if isinstance(visual, VisualPlan):
        visual = visual.model_dump()
    visual = VisualPlan.model_validate(visual)
    if visual.kind not in MATH_VISUALS:
        raise ValueError("This visual needs its approved non-mathematical renderer")
    heading = getattr(beat, "heading", None)
    if not isinstance(heading, str) or not heading.strip() or len(heading) > 80:
        raise ValueError("Concept animation requires a reviewed heading of at most 80 characters")
    if style.width / style.height < 1.5:
        raise ValueError("Concept recipes currently require a landscape frame")
    values = {
        "KIND": visual.kind, "FOCUS": visual.focus,
        "LABELS": list(visual.labels), "VALUES": list(visual.values),
        "POINTS": list(visual.points), "HEADING": heading,
        "DURATION": float(duration), "FONT": style.font,
        "FOREGROUND": style.foreground, "BACKGROUND": style.background,
        "ACCENT": style.accent,
    }
    return "".join(f"{key} = {value!r}\n" for key, value in values.items()) + _TEMPLATE


def render_concept(beat, style: StyleContract, duration: float, directory: Path) -> Path:
    """Render the reviewed mechanism, failing closed on invalid or broken output."""
    source = _concept_source(beat, style, duration)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="concept-", dir=directory))
    (work / "scene.py").write_text(source, encoding="utf-8")
    raw = sandbox_render(work, style)
    bounds = json.loads((work / "bounds.json").read_text(encoding="utf-8"))
    if bounds:
        raise RuntimeError("Concept animation exceeded its frame: " + "; ".join(bounds))
    raw_duration = float(probe(raw, isolated=True)["format"]["duration"])
    if abs(raw_duration - duration) > 1 / style.fps + .002:
        raise RuntimeError(f"Concept duration differs from narration: {raw_duration}s")
    clip = normalize(raw, work / "clip.mp4", style, duration, isolated=True)
    errors, _ = validate(clip, style, duration)
    if errors:
        raise RuntimeError("Concept animation failed validation: " + "; ".join(errors))
    (work / "concept.json").write_text(json.dumps({
        "kind": beat.visual_plan.kind, "focus": beat.visual_plan.focus,
        "renderer": "trusted_manim_concept", "duration": duration,
        "illustrative": True, "status": "ok",
    }, indent=2), encoding="utf-8")
    return clip
