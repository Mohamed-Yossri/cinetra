from pathlib import Path

import pytest

from cinetra.cli import digest
from cinetra.education import LessonPlan, plan_lesson, split_script, _contrast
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


def test_long_unpunctuated_authored_script_has_bounded_beats():
    script = " ".join(["photosynthesis"] * 800)
    plan = plan_lesson(title="Photosynthesis", subject="how plants grow", script=script,
                       density="balanced", length="deep")
    assert " ".join(beat.narration for beat in plan.beats) == script
    assert len(plan.beats) <= 36
    assert all(len(beat.narration) <= 1000 for beat in plan.beats)


def test_short_sentences_and_long_words_preserve_authored_order():
    script = "Hi. " + " ".join(["characteristically"] * 75) + ". Why?"
    chunks = split_script(script)
    assert " ".join(chunks) == script
    assert all(8 <= len(chunk) <= 1000 for chunk in chunks)


@pytest.mark.parametrize("suggestions", [None, {}, "invalid", [None], [{
    "heading": "  ", "visual_prompt": "x", "search_term": {"wrong": "type"},
}]])
def test_malformed_optional_visual_hints_keep_authored_script(suggestions):
    import json

    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": suggestions, "theme_name": " "})

    plan = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT,
                       density="accessible", length="short", client=Planner())
    assert " ".join(beat.narration for beat in plan.beats) == SCRIPT
    assert plan.theme_name == "Subject-inspired"


@pytest.mark.parametrize("background", ["#777777", "#8A8A8A", "#238F55", "#101827", "#FEFEFE"])
def test_repaired_palette_meets_text_and_accent_contrast(background):
    import json

    class Planner:
        def complete(self, prompt):
            return json.dumps({"background": background, "foreground": background,
                               "accent": background})

    plan = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT,
                       density="accessible", length="short", client=Planner())
    assert _contrast(plan.style.background, plan.style.foreground) >= 4.5
    assert _contrast(plan.style.background, plan.style.accent) >= 3


def test_non_text_ai_script_is_rejected():
    class Planner:
        def complete(self, prompt):
            return '{"script": ["This is not narration"]}'

    with pytest.raises(ValueError, match="narration script"):
        plan_lesson(title="Moon", subject="Moon orbit", script="",
                    density="accessible", length="short", client=Planner())


def test_video_direction_and_source_material_are_in_approved_plan():
    import json

    class Planner:
        def __init__(self):
            self.prompts = []

        def complete(self, prompt):
            self.prompts.append(prompt)
            return json.dumps({"beats": [{"source_ids": ["source-01", "invented"]}]})

    client = Planner()
    source = {"id": "source-01", "title": "Orbit", "url": "https://en.wikipedia.org/wiki/Orbit",
              "excerpt": "An orbit is the curved trajectory of an object around a celestial body."}
    plan = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT, density="accessible",
                       length="short", client=client, mode="fun", audience="beginners",
                       voice="af_bella", sources=(source,))
    assert plan.schema_version == 2 and plan.mode == "fun"
    assert plan.beats[0].source_ids == ("source-01",)
    assert "curved trajectory" in client.prompts[0]
    changed = plan.model_dump(mode="json")
    changed["sources"][0]["excerpt"] += " A reviewed addition."
    assert digest(plan) != digest(LessonPlan.model_validate(changed))
    changed["beats"][0]["source_ids"] = ["invented"]
    with pytest.raises(ValueError, match="attached sources"):
        LessonPlan.model_validate(changed)


def test_legacy_lesson_approval_hash_remains_valid():
    import hashlib
    import json

    modern = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT,
                         density="accessible", length="short")
    legacy = modern.model_dump(mode="json")
    for field in ("schema_version", "mode", "audience", "sources", "duration_mode", "target_seconds"):
        legacy.pop(field)
    for beat in legacy["beats"]:
        beat.pop("source_ids")
        beat.pop("layout")
        beat.pop("labels")
        beat.pop("visual_plan")
    original_json = json.dumps(legacy, ensure_ascii=False, separators=(",", ":"))
    loaded = LessonPlan.model_validate(legacy)
    assert digest(loaded) == hashlib.sha256(original_json.encode()).hexdigest()
    legacy["mode"] = "fun"
    with pytest.raises(ValueError, match="version 2"):
        LessonPlan.model_validate(legacy)


def test_version_two_approval_hash_excludes_new_recipe_default():
    import hashlib
    import json

    plan = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT,
                       density="accessible", length="short", animated=False)
    original = plan.model_dump(mode="json")
    original.pop("duration_mode")
    original.pop("target_seconds")
    for beat in original["beats"]:
        beat.pop("visual_plan")
    original_json = json.dumps(original, ensure_ascii=False, separators=(",", ":"))
    loaded = LessonPlan.model_validate(original)
    assert loaded.schema_version == 2
    assert digest(loaded) == hashlib.sha256(original_json.encode()).hexdigest()
    changed = loaded.model_dump(mode="json")
    changed["beats"][0]["visual_plan"] = {
        "kind": "orbit", "actions": ["Introduce the central body", "Move the orbiting body"],
    }
    with pytest.raises(ValueError, match="version 3"):
        LessonPlan.model_validate(changed)


def test_reviewed_layout_uses_trusted_motion_and_is_hashed():
    import json

    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": [{"layout": "comparison", "labels": ["Inward pull", "Forward motion"]}]})

    plan = plan_lesson(title="Moon", subject="Moon orbit", script=SCRIPT,
                       density="accessible", length="short", client=Planner())
    assert plan.beats[0].layout == "comparison"
    assert plan.beats[0].renderer == "ffmpeg"
    changed = plan.model_dump(mode="json")
    changed["beats"][0]["labels"][0] = "Changed meaning"
    assert digest(plan) != digest(LessonPlan.model_validate(changed))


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
    import json
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["approved_plan_sha256"] == digest(plan)
    assert len(manifest["beats"]) == len(plan.beats)
    assert manifest["manim_fallback_count"] == sum(beat.renderer == "manim" for beat in plan.beats)
    assert all(beat["caption_method"] in ("kokoro_verified_phrase", "estimated_text_proportion")
               for beat in manifest["beats"])
    assert (tmp_path / "credits.txt").exists()
    assert (tmp_path / "references.txt").exists()


def test_card_text_fits_without_dropping_long_words(tmp_path):
    from PIL import Image, ImageDraw
    from cinetra.education_media import _fit_text

    canvas = Image.new("RGB", (1280, 720))
    draw = ImageDraw.Draw(canvas)
    title = "Pneumonoultramicroscopicsilicovolcanoconiosis and understanding scientific language"
    font, lines, leading = _fit_text(draw, title, 500, 330, bold=True)
    assert "".join("".join(lines).split()) == "".join(title.split())
    assert len(lines) * leading <= 330
    assert all(draw.textbbox((0, 0), line, font=font)[2] <= 500 for line in lines)


def test_webvtt_preserves_literal_markup_and_timestamps_in_narration():
    from cinetra.education_media import _caption_block

    text = "<b>literal</b> &amp; 12:00:00,100"
    cue = _caption_block(1, 0, 2.5, text, webvtt=True)
    assert "00:00:00.000 --> 00:00:02.500" in cue
    assert "&lt;b&gt;literal&lt;/b&gt; &amp;amp; 12:00:00,100" in cue


@pytest.mark.parametrize("version", [2, 3, 4])
def test_short_hook_keeps_speech_and_caption_timing_while_v3_pads_visual_tail(tmp_path, monkeypatch, version):
    import math
    import sys
    from types import SimpleNamespace
    import numpy as np
    import soundfile as sf
    from cinetra import education_media

    model_dir = tmp_path / "data/models/kokoro"
    model_dir.mkdir(parents=True)
    (model_dir / "kokoro-v1.0.onnx").touch()
    (model_dir / "voices-v1.0.bin").touch()
    monkeypatch.setattr(education_media, "__file__", str(tmp_path / "src/cinetra/education_media.py"))
    waveform = (.2 * np.sin(np.arange(12000) * .05)).astype(np.float32)

    class Voice:
        def __init__(self, *args):
            self.tokenizer = SimpleNamespace(phonemize=lambda text, **kwargs: text)
        def create(self, text, **kwargs):
            assert text == "Look closer."
            return waveform, 24000

    monkeypatch.setitem(sys.modules, "kokoro_onnx", SimpleNamespace(Kokoro=Voice))
    item = SimpleNamespace(schema_version=version, style=SimpleNamespace(fps=30), voice="af_heart",
                           beats=[SimpleNamespace(id="beat-01", narration="Look closer.")])
    result = education_media.synthesize_voice(item, tmp_path)[0]
    assert result.spoken_duration == .5
    # The final scene keeps the two-second minimum plus a closing pause.
    assert result.visual_duration == (3.5 if version >= 3 else math.ceil(.95 * 30) / 30)
    assert max(cue.end for cue in result.captions.cues) <= .5
    samples, rate = sf.read(result.path)
    assert len(samples) == len(waveform) and rate == 24000
