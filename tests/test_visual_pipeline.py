"""The animated contract must execute its visuals or report failure, never cards."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from cinetra.cli import digest
from cinetra.contracts import SceneSpec, StyleContract
from cinetra.education import LessonBeat, LessonPlan, plan_lesson, split_script
from cinetra.visual_director import VisualPlanningError, direct_visual, known_visual, recipe_actions
from cinetra.visual_plan import VisualPlan
from cinetra.visual_runtime import VisualRenderError, motion_report, render_visual


SCRIPT = (
    "A support vector machine separates two groups of examples with a decision boundary. "
    "The nearest support vectors define a margin around that boundary. "
    "A kernel can represent curved patterns in a higher dimensional feature space. "
    "The resulting classifier predicts which group contains a new point."
)
UNKNOWN = (
    "A community archive preserves letters and photographs from local families. "
    "Volunteers describe each collection, record its provenance, and help visitors "
    "explore how the material connects to the history of their town."
)
STYLE = StyleContract(width=640, height=360, fps=12)


def recipe(kind="scatter", **updates):
    values = {"kind": kind, "labels": ("First group", "Second group"),
              "actions": ("Introduce the explanatory objects", "Change their visible state")}
    if kind in {"image", "cutout"}:
        values["asset_query"] = "Earth Moon"
    if kind == "illustration":
        values["image_prompt"] = "A clearly illustrative astronomical scene with two distinct objects"
    if kind == "bars":
        values["values"] = (2, 4)
    return VisualPlan(**(values | updates))


def beat(kind="scatter", index=1, **updates):
    visual = recipe(kind, **updates)
    return LessonBeat(id=f"beat-{index:02d}", heading="An explanatory mechanism",
                      narration="We use a small illustrative example to show how these objects change and relate to each other throughout the explanation.",
                      visual=kind if kind in {"image", "cutout"} else "diagram",
                      renderer=visual.engine, visual_prompt="Show the objects and animate their changing relationship",
                      visual_plan=visual)


def plan(*kinds):
    return LessonPlan(title="Visual contract", subject="An illustrative explanation",
                      density="balanced", length="short", style=STYLE, theme_name="Clear mechanisms",
                      schema_version=3, beats=tuple(beat(kind, index) for index, kind in enumerate(kinds, 1)))


def test_long_svm_plan_routes_every_scene_without_the_old_two_diagram_cap():
    narration = " ".join([SCRIPT] * 5)
    result = plan_lesson(title="Classification", subject="Support vector machines", script=narration,
                         density="balanced", length="standard", animated=True)
    assert result.schema_version == 3
    assert len(result.beats) > 4
    assert all(item.renderer == "manim" for item in result.beats)
    assert {item.visual_plan.kind for item in result.beats} == {"scatter", "feature_space"}
    assert " ".join(item.narration for item in result.beats) == narration
    assert all(item.layout == "summary" and not item.labels for item in result.beats)


def test_unknown_topic_needs_an_executable_visual_design_and_preserves_script():
    with pytest.raises(VisualPlanningError) as exc:
        plan_lesson(title="Our archive", subject="community archives", script=UNKNOWN,
                    density="balanced", length="short", animated=True)
    assert exc.value.script == UNKNOWN


def test_partial_visual_plan_does_not_turn_remaining_beats_into_cards():
    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": [{"visual_plan": recipe("process").model_dump(mode="json")}]})

    narration = " ".join([UNKNOWN] * 3)
    with pytest.raises(VisualPlanningError) as exc:
        plan_lesson(title="Our archive", subject="community archives", script=narration,
                    density="balanced", length="standard", animated=True, client=Planner())
    assert exc.value.script == narration


def test_planner_example_requires_a_visual_recipe_per_chunk():
    class Planner:
        def complete(self, prompt):
            assert '"visual_plan"' in prompt
            assert "exactly one item for each numbered chunk" in prompt
            return json.dumps({"beats": [{"visual_plan": {"kind": "image", "asset_query": "archive letters"}}
                                         for _ in split_script(UNKNOWN)]})

    result = plan_lesson(title="Our archive", subject="community archives", script=UNKNOWN,
                         density="balanced", length="short", animated=True, client=Planner())
    assert all(beat.visual_plan.kind == "image" and beat.renderer == "revideo" for beat in result.beats)
    assert all(len(beat.visual_plan.actions) == 2 for beat in result.beats)


def test_former_planner_image_and_process_hints_become_real_motion_scenes():
    narration = " ".join([UNKNOWN] * 2)
    chunks = split_script(narration)

    class Planner:
        def complete(self, prompt):
            hints = [{"visual": "image", "search_term": "archive letters photographs"},
                     {"layout": "sequence", "labels": ["Describe", "Catalog", "Explore"]}]
            return json.dumps({"beats": [hints[index % 2] for index in range(len(chunks))]})

    result = plan_lesson(title="Our archive", subject="community archives", script=narration,
                         density="balanced", length="short", animated=True, client=Planner())
    assert {beat.visual_plan.kind for beat in result.beats} == {"image", "process"}
    assert all(beat.renderer == "revideo" for beat in result.beats)


def test_idea_only_planning_repairs_missing_scenes_without_rewriting_narration():
    narration = " ".join([UNKNOWN] * 4)
    class Planner:
        prompts = []

        def complete(self, prompt, **kwargs):
            self.prompts.append(prompt)
            if len(self.prompts) == 1:
                return json.dumps({"script": narration})
            if len(self.prompts) == 2:
                return json.dumps({"beats": [{}]})
            assert "Repair only these missing" in prompt
            assert "1." in prompt
            return json.dumps({"beats": [{"index": i + 1, "visual_plan": {
                "kind": "image", "asset_query": "archive letters photographs"}} for i in range(len(split_script(narration)))]})

    planner = Planner()
    result = plan_lesson(title="Our archive", subject="community archives", script="",
                         density="balanced", length="short", animated=True, client=planner)
    assert len(planner.prompts) == 3
    assert " ".join(beat.narration for beat in result.beats) == narration
    assert result.beats[0].visual_plan.kind == "image"
    assert result.beats[0].renderer == "revideo"


def test_visual_repair_replaces_a_scene_over_the_illustration_budget():
    narration = " ".join([UNKNOWN] * 3)

    class Planner:
        calls = 0

        def complete(self, prompt, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return json.dumps({"beats": [{"visual_plan": {
                    "kind": "illustration", "image_prompt": "An illustrated archive with letters and photographs"}}
                    for _ in split_script(narration)]})
            return json.dumps({"beats": [{"index": 3, "visual_plan": {
                "kind": "image", "asset_query": "archive letters photographs"}}]})

    result = plan_lesson(title="Our archive", subject="community archives", script=narration,
                         density="balanced", length="standard", animated=True, client=Planner())
    assert [beat.visual_plan.kind for beat in result.beats] == ["illustration", "illustration", "image"]


@pytest.mark.parametrize("subject,narration", [
    ("Planet Earth", "Forests shelter animals and store carbon in growing trees."),
    ("The solar system and planetary orbits", "The atmosphere scatters sunlight and changes the color of the sky."),
    ("Ocean waves", "The beach supports nesting birds and fragile coastal habitats."),
    ("Waves of migration", "Families moved across the border during a wave of migration."),
    ("Forest fire frequency", "The frequency of forest fires changes as dry weather persists."),
])
def test_topic_keywords_do_not_invent_a_mechanism_for_an_unrelated_beat(subject, narration):
    assert known_visual(narration, subject, "A useful explanation") is None


@pytest.mark.parametrize("narration,subject,kind", [
    ("The Moon orbits Earth as gravity bends its path.", "The Moon", "orbit"),
    ("The satellite is circling around the center.", "A moving satellite", "orbit"),
    ("Gravity and forward motion curve the Moon's path around Earth.", "The Moon", "orbit"),
    ("A wave propagates through the medium.", "Motion", "wave"),
    ("Increasing frequency packs more cycles into each second.", "Sound waves", "wave"),
])
def test_local_fallback_requires_the_narrated_orbital_or_wave_mechanism(narration, subject, kind):
    assert known_visual(narration, subject, "A useful explanation").kind == kind


@pytest.mark.parametrize("kind,repetitions", [("generated", 5), ("kinetic", 2), ("illustration", 3)])
def test_aggregate_visual_budget_failure_preserves_generated_narration(kind, repetitions):
    narration = " ".join([UNKNOWN] * max(10, repetitions))

    class Planner:
        calls = 0
        def complete(self, prompt):
            self.calls += 1
            if self.calls == 1:
                return json.dumps({"script": narration})
            return json.dumps({"beats": [{"visual_plan": recipe(kind).model_dump(mode="json")}
                                         for _ in split_script(narration)]})

    with pytest.raises(VisualPlanningError) as exc:
        plan_lesson(title="A community archive", subject="community archives", script="",
                    density="balanced", length="standard", animated=True, client=Planner())
    assert exc.value.script == narration


def test_invalid_user_fields_are_not_reclassified_as_incomplete_visual_design():
    with pytest.raises(ValueError) as exc:
        plan_lesson(title="", subject="support vector machines", script=SCRIPT,
                    density="balanced", length="short", animated=True)
    assert not isinstance(exc.value, VisualPlanningError)


def test_reviewed_revideo_process_and_image_are_actual_approved_routes():
    narration = UNKNOWN + " " + UNKNOWN

    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": [
                {"heading": "Explore the archive", "visual_plan": recipe(kind).model_dump(mode="json")}
                for kind in ("process", "image")[:len(split_script(narration))]
            ]})

    result = plan_lesson(title="Our archive", subject="community archives", script=narration,
                         density="balanced", length="short", animated=True, client=Planner())
    assert result.schema_version == 3
    assert all(item.renderer == "revideo" for item in result.beats)
    assert result.beats[0].visual_plan.kind == "process"
    assert {item.visual_plan.kind for item in result.beats} == {"process", "image"}
    assert " ".join(item.narration for item in result.beats) == narration


def test_trusted_recipe_actions_describe_implemented_motion_not_ignored_ai_promises():
    proposed = recipe("wave", actions=("Turn every particle into a dragon", "Show an invented scientific claim"))
    approved = direct_visual("A wave travels through a medium.", "Waves", "Wave motion",
                             {"visual_plan": proposed.model_dump(mode="json")})
    assert approved.actions == recipe_actions("wave")
    assert "dragon" not in " ".join(approved.actions)


@pytest.mark.parametrize("narration,proposed,expected,focus,heading", [
    ("A kernel represents curved patterns by lifting the examples into a higher dimensional feature space, where a plane can separate the two groups.",
     recipe("scatter", focus="separate"), "feature_space", "transform", "Lift into a feature space"),
    ("The classifier can predict the group of a new point by checking which side of the learned decision boundary contains that unseen example.",
     recipe("scatter", focus="transform"), "scatter", "classify", "Predict a new example"),
])
def test_classifier_visual_and_heading_follow_the_narrated_mechanism(narration, proposed, expected, focus, heading):
    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": [{"heading": "A mismatched planner heading",
                                           "visual_plan": proposed.model_dump(mode="json")}]})

    result = plan_lesson(title="SVM", subject="Support vector machines", script=narration,
                         density="balanced", length="short", animated=True, client=Planner())
    assert result.beats[0].visual_plan.kind == expected
    assert result.beats[0].visual_plan.focus == focus
    assert result.beats[0].heading == heading
    assert result.beats[0].narration == narration
    if expected == "feature_space":
        assert result.beats[0].visual_plan.labels[:2] == ("Inner class", "Outer class")
        assert result.beats[0].visual_plan.labels[2:] == ("Radial feature", "Separating plane")


@pytest.mark.parametrize("kind", ["scatter", "feature_space", "bars", "orbit", "wave", "network",
                                  "process", "comparison", "image", "cutout", "illustration", "generated"])
def test_every_recipe_has_an_explicit_matching_engine(kind):
    result = plan(kind)
    wrong = result.model_dump(mode="json")
    wrong["beats"][0]["renderer"] = "ffmpeg"
    with pytest.raises(ValueError, match="matching renderer"):
        LessonPlan.model_validate(wrong)


def test_required_recipe_cannot_be_missing_or_replaced_by_legacy_layout():
    raw = plan("orbit").model_dump(mode="json")
    raw["beats"][0]["visual_plan"] = None
    with pytest.raises(ValueError, match="executable visual recipe"):
        LessonPlan.model_validate(raw)
    raw = plan("orbit").model_dump(mode="json")
    raw["beats"][0].update(layout="sequence", labels=["Before", "After"])
    with pytest.raises(ValueError, match="legacy label layouts"):
        LessonPlan.model_validate(raw)


def test_generated_scene_cap_and_typography_share_cannot_be_bypassed():
    assert len(plan("generated", "generated", "generated", "generated", "orbit").beats) == 5
    with pytest.raises(ValueError, match="at most four"):
        plan(*(["generated"] * 5))
    assert len(plan("kinetic", "orbit", "wave", "scatter", "bars").beats) == 5
    with pytest.raises(ValueError, match="Typography cannot replace"):
        plan("kinetic", "kinetic", "orbit", "wave", "scatter")


def test_even_a_single_beat_video_requires_an_explanatory_visual():
    with pytest.raises(ValueError, match="non-typography visual"):
        plan("kinetic")
    assert len(plan("kinetic", "orbit").beats) == 2


def test_local_illustrations_are_capped_without_limiting_trusted_visuals():
    assert len(plan("illustration", "illustration", "orbit", "scatter", "bars").beats) == 5
    with pytest.raises(ValueError, match="at most two locally generated illustrations"):
        plan("illustration", "illustration", "illustration", "orbit")


@pytest.mark.parametrize("kind", ["network", "process", "comparison"])
def test_structured_motion_requires_explanatory_labels(kind):
    with pytest.raises(ValueError, match="at least two"):
        LessonPlan(title="Incomplete", subject="Missing concepts", density="balanced", length="short",
                   style=STYLE, theme_name="Readable", schema_version=3,
                   beats=(beat(kind, labels=("Only one",)),))


@pytest.mark.parametrize("field,value", [
    ("focus", "margin"), ("labels", ["Different group", "Second group"]),
    ("points", [[-.5, 0, 0], [.5, 0, 1]]),
    ("actions", ["A different first action", "A different second action"]),
])
def test_reviewed_visual_data_changes_the_approval_hash(field, value):
    original = plan("scatter")
    raw = original.model_dump(mode="json")
    raw["beats"][0]["visual_plan"][field] = value
    assert digest(LessonPlan.model_validate(raw)) != digest(original)


@pytest.mark.parametrize("kind,field,value", [("bars", "values", [3, 8]),
                                              ("image", "asset_query", "Mars rover"),
                                              ("illustration", "image_prompt", "An original illustrative robot sorting colored tokens")])
def test_approved_numbers_and_asset_requests_are_hashed(kind, field, value):
    original = plan(kind)
    raw = original.model_dump(mode="json")
    raw["beats"][0]["visual_plan"][field] = value
    assert digest(LessonPlan.model_validate(raw)) != digest(original)


def test_missing_required_image_fails_before_any_motion_template(tmp_path, monkeypatch):
    from cinetra import lesson_revideo

    def forbidden(*args, **kwargs):
        pytest.fail("A missing image must not become a template or decorative icon")
    monkeypatch.setattr(lesson_revideo, "render_motion", forbidden)
    with pytest.raises(VisualRenderError, match="No suitable licensed image"):
        render_visual(beat("image"), STYLE, 3, tmp_path)


def test_missing_custom_provider_cannot_use_deterministic_title_fallback(tmp_path):
    with pytest.raises(VisualRenderError, match="provider is unavailable"):
        render_visual(beat("generated"), STYLE, 3, tmp_path)


def test_math_failure_propagates_without_publishing_a_card(tmp_path, monkeypatch):
    from cinetra import concept_motion

    def broken(*args, **kwargs):
        raise RuntimeError("private-provider-response")
    monkeypatch.setattr(concept_motion, "render_concept", broken)
    with pytest.raises(VisualRenderError, match="No slide substitute") as exc:
        render_visual(beat("scatter"), STYLE, 3, tmp_path)
    assert "private-provider-response" not in str(exc.value)
    assert json.loads((tmp_path / "visual-failure.json").read_text()) == {
        "beat": "beat-01", "kind": "scatter", "exception_type": "RuntimeError",
    }
    assert not list(tmp_path.glob("*.mp4"))


def test_lesson_does_not_compose_cards_when_its_required_visual_fails(tmp_path, monkeypatch):
    from cinetra import education_media, visual_runtime

    monkeypatch.setattr(education_media, "synthesize_voice", lambda *args: [
        SimpleNamespace(path=tmp_path / "narration.wav", visual_duration=3),
    ])
    def forbidden(*args, **kwargs):
        pytest.fail("Version 3 must never enter the legacy card path")
    monkeypatch.setattr(education_media, "draw_beat", forbidden)
    monkeypatch.setattr(education_media, "_render_card_clip", forbidden)
    def missing(*args, **kwargs):
        raise VisualRenderError("beat-01", "Required animation unavailable")
    monkeypatch.setattr(visual_runtime, "render_visual", missing)
    with pytest.raises(VisualRenderError, match="Required animation unavailable"):
        education_media.render_lesson(plan("orbit"), tmp_path)
    assert not (tmp_path / "output.mp4").exists()


def test_strict_generated_repair_failure_does_not_make_a_third_provider_call(tmp_path, monkeypatch):
    from cinetra import manim_backend

    class Provider:
        calls = 0
        def complete(self, prompt, **kwargs):
            self.calls += 1
            assert not kwargs.get("vision")
            if self.calls == 1:
                return "from manim import *\nclass GeneratedScene(Scene):\n def construct(self):\n  self.add(Circle())"
            raise RuntimeError("Repair request unavailable")

    def failed_render(*args, **kwargs):
        raise RuntimeError("Animation validation failed")
    monkeypatch.setattr(manim_backend, "sandbox_render", failed_render)
    provider = Provider()
    renderer = manim_backend.ManimRenderer(tmp_path, provider, attempts=2,
                                          allow_fallback=False, vision_repair=False)
    with pytest.raises(RuntimeError, match="no fallback"):
        renderer.render(SceneSpec(id="strict", title="Required mechanism", prompt="Animate two related objects", duration=3), STYLE)
    assert provider.calls == 2
    report = json.loads((tmp_path / "strict/report.json").read_text())
    assert report[-1]["status"] == "repair_unavailable"
    assert not any(item.get("fallback") for item in report)
    assert len(list((tmp_path / "strict").glob("attempt-*"))) == 1


def test_motion_gate_rejects_static_output_and_accepts_actual_changes(tmp_path):
    from cinetra.process import run_captured

    static, moving = tmp_path / "static.mp4", tmp_path / "moving.mp4"
    for target, source in ((static, "color=c=0x152435:size=320x180:rate=12:duration=3"),
                           (moving, "testsrc2=size=320x180:rate=12:duration=3")):
        result = run_captured(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", source,
                               "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)], timeout=30)
        assert result.returncode == 0, result.stderr
    with pytest.raises(RuntimeError, match="stayed static"):
        motion_report(static, 3)
    report = motion_report(moving, 3)
    assert report["changed_pairs"] >= 2
    assert report["mean_difference"] > 0
