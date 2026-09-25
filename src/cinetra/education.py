"""Script-first educational video contracts and planning.

The approved lesson contains the exact narration and visual choices. Rendering may
fetch licensed assets, but it never rewrites the script after approval.
"""

import json
import re
from typing import Literal

from pydantic import Field, model_validator

from .contracts import Contract, StyleContract
from .nim import NIMClient


LENGTHS = {"short": (70, 140), "standard": (180, 300), "deep": (360, 560)}
VISUALS = ("diagram", "image", "cutout", "typography")


class LessonBeat(Contract):
    id: str = Field(pattern=r"^beat-[0-9]{2}$")
    narration: str = Field(min_length=8, max_length=1000)
    visual: Literal["diagram", "image", "cutout", "typography"]
    renderer: Literal["manim", "ffmpeg"] = "ffmpeg"
    visual_prompt: str = Field(min_length=3, max_length=300)
    heading: str = Field(min_length=1, max_length=80)
    search_term: str = Field(default="", max_length=100)
    estimated_cost_usd: Literal[0] = 0


class LessonPlan(Contract):
    kind: Literal["education"] = "education"
    title: str = Field(min_length=1, max_length=100)
    subject: str = Field(min_length=3, max_length=300)
    density: Literal["accessible", "balanced", "detailed"]
    length: Literal["short", "standard", "deep"]
    style: StyleContract
    theme_name: str = Field(min_length=3, max_length=60)
    music_mood: Literal["curious", "warm", "cinematic", "calm"] = "curious"
    voice: str = "af_heart"
    beats: tuple[LessonBeat, ...] = Field(min_length=1, max_length=36)
    cost_ceiling_usd: Literal[0] = 0

    @model_validator(mode="after")
    def unique_beats(self):
        if len({beat.id for beat in self.beats}) != len(self.beats):
            raise ValueError("Beat IDs must be unique")
        total_words = sum(len(beat.narration.split()) for beat in self.beats)
        if not 20 <= total_words <= 800:
            raise ValueError("Lesson narration must total 20 to 800 words")
        if sum(beat.renderer == "manim" for beat in self.beats) > 2:
            raise ValueError("At most two generated diagrams are supported per lesson")
        return self


def _sentences(script: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", script.strip()) if s.strip()]


def split_script(script: str, target_words: int = 35) -> list[str]:
    parts, current = [], []
    for sentence in _sentences(script):
        words = sentence.split()
        if current and len(" ".join(current).split()) + len(words) > target_words:
            parts.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        parts.append(" ".join(current))
    return parts


def _json_object(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The planner did not return JSON")
    return json.loads(raw[start : end + 1])


def _safe_color(value, fallback):
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback


def _luminance(color):
    rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return .2126 * channels[0] + .7152 * channels[1] + .0722 * channels[2]


def _contrast(a, b):
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def _fallback_visual(text: str, index: int) -> str:
    lower = text.lower()
    if any(word in lower for word in ("orbit", "force", "cell", "atom", "cycle", "process", "system", "equation", "graph", "data", "percent")):
        return "diagram"
    if any(word in lower for word in ("imagine", "picture", "look", "earth", "ocean", "history", "animal", "forest")):
        return "image"
    return ("typography", "cutout", "image")[index % 3]


def _make_beats(script: str, suggestions: list | None = None) -> tuple[LessonBeat, ...]:
    chunks = split_script(script)
    if not chunks or len(chunks) > 36:
        raise ValueError("Script must contain 1 to 36 short visual beats")
    beats = []
    manim_count = 0
    for index, narration in enumerate(chunks):
        hint = suggestions[index] if suggestions and index < len(suggestions) and isinstance(suggestions[index], dict) else {}
        visual = hint.get("visual") if hint.get("visual") in VISUALS else _fallback_visual(narration, index)
        renderer = "manim" if visual == "diagram" and manim_count < 2 else "ffmpeg"
        manim_count += renderer == "manim"
        heading = str(hint.get("heading") or " ".join(narration.split()[:5])).strip()[:80]
        beats.append(LessonBeat(
            id=f"beat-{index + 1:02d}", narration=narration, visual=visual, renderer=renderer,
            visual_prompt=str(hint.get("visual_prompt") or narration)[:300],
            heading=heading, search_term=str(hint.get("search_term") or heading)[:100],
        ))
    return tuple(beats)


def plan_lesson(*, title: str, subject: str, script: str, density: str, length: str, client: NIMClient | None = None) -> LessonPlan:
    """One bounded planning call; supplied narration remains byte-for-byte in order."""
    if length not in LENGTHS:
        raise ValueError("Invalid length")
    if not script:
        if client is None:
            raise ValueError("A script or an available script planner is required")
        low, high = LENGTHS[length]
        raw = client.complete(
            "Write a clear, accurate English educational voiceover as JSON with one key, "
            '"script". No Markdown. Topic: ' + subject + ". Audience depth: " + density +
            f". Aim for {low}-{high} spoken words. Open with a concrete question, explain a mechanism "
            "with an example, and end with a useful takeaway. Do not invent statistics, quotes, "
            "or citations. Use short sentences suitable for narration."
        )
        script = str(_json_object(raw)["script"]).strip()
    if not 20 <= len(script.split()) <= 800:
        raise ValueError("Script must be between 20 and 800 words")
    suggestions, theme = [], {}
    if client is not None:
        try:
            raw = client.complete(
                "Plan visuals for this exact educational narration. Do not rewrite it. Return only JSON: "
                '{"theme_name":"...","background":"#RRGGBB","foreground":"#RRGGBB",'
                '"accent":"#RRGGBB","music_mood":"curious|warm|cinematic|calm",'
                '"beats":[{"heading":"short phrase","visual":"diagram|image|cutout|typography",'
                '"visual_prompt":"what to show","search_term":"concrete image query"}]}. '
                "Choose colors that fit the subject and maintain text contrast. Use diagrams for mechanisms "
                "and data, photographs for real places/objects, and cutouts for tangible objects. "
                "Provide one beat per numbered chunk. Chunks:\n" +
                "\n".join(f"{i + 1}. {chunk}" for i, chunk in enumerate(split_script(script))),
            )
            theme = _json_object(raw)
            suggestions = theme.get("beats", [])
        except Exception:
            # A planning outage must not destroy an authored script.
            pass
    background = _safe_color(theme.get("background"), "#101827")
    foreground = _safe_color(theme.get("foreground"), "#F3F7FF")
    accent = _safe_color(theme.get("accent"), "#55DDCC")
    if _contrast(background, foreground) < 4.5:
        foreground = "#101827" if _luminance(background) > .25 else "#F3F7FF"
    if _contrast(background, accent) < 3:
        accent = "#28725E" if _luminance(background) > .25 else "#55DDCC"
    style = StyleContract(
        width=1280, height=720, fps=30,
        background=background, foreground=foreground, accent=accent,
    )
    mood = theme.get("music_mood", "curious")
    return LessonPlan(
        title=title, subject=subject, density=density, length=length, style=style,
        theme_name=str(theme.get("theme_name") or "Subject-inspired")[:60],
        music_mood=mood if mood in ("curious", "warm", "cinematic", "calm") else "curious",
        beats=_make_beats(script, suggestions),
    )
