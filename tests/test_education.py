from pathlib import Path

import pytest

from cinetra.cli import digest
from cinetra.education import LessonPlan, plan_lesson
from cinetra.education_media import render_lesson


SCRIPT = (
    "Why does the Moon orbit Earth? Gravity pulls it inward while its motion carries it forward. "
    "Together, those effects curve its path. Imagine swinging a ball on a string. "
    "The string changes the ball's direction; gravity plays a similar role in space."
)


def test_authored_script_is_preserved_and_approval_covers_narration():
    plan = plan_lesson(title="The Moon's path", subject="orbits", script=SCRIPT,
                       density="accessible", length="short")
    assert " ".join(beat.narration for beat in plan.beats) == SCRIPT
    changed = plan.model_dump(mode="json")
    changed["beats"][0]["narration"] += " This is a changed claim."
    assert digest(plan) != digest(LessonPlan.model_validate(changed))
    assert plan.style.width == 1280 and plan.style.height == 720
    assert all(beat.estimated_cost_usd == 0 for beat in plan.beats)


def test_topic_draft_uses_planned_theme_with_readable_contrast():
    class Planner:
        calls = 0

        def complete(self, prompt):
            self.calls += 1
            if self.calls == 1:
                return '{"script": "' + SCRIPT + '"}'
            return '{"theme_name":"Lunar orbit","background":"#101827","foreground":"#101827","accent":"#101827","music_mood":"curious","beats":[{"heading":"The orbit","visual":"diagram","visual_prompt":"Show Earth and Moon in orbit","search_term":"Earth Moon"}]}'

    client = Planner()
    plan = plan_lesson(title="Moon", subject="Moon orbit", script="", density="accessible",
                       length="short", client=client)
    assert client.calls == 2
    assert plan.theme_name == "Lunar orbit"
    assert plan.style.foreground != plan.style.background
    assert plan.style.accent != plan.style.background
    assert plan.beats[0].renderer == "manim"


def test_local_lesson_has_voice_music_captions_and_valid_video(tmp_path, monkeypatch):
    from cinetra import education_media

    monkeypatch.setattr(education_media, "licensed_image", lambda *args, **kwargs: None)
    plan = plan_lesson(title="The Moon's path", subject="orbits", script=SCRIPT,
                       density="accessible", length="short")
    output = render_lesson(plan, tmp_path)
    assert output.exists() and output.stat().st_size > 100_000
    assert (tmp_path / "captions.srt").read_text().count("-->") >= len(plan.beats)
    assert (tmp_path / "captions.vtt").read_text().startswith("WEBVTT")
    assert (tmp_path / "music.wav").exists()
    assert (tmp_path / "manifest.json").exists()
