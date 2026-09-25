"""Execute approved visual recipes. Essential visuals fail closed, never to slides."""

import json
from pathlib import Path
import numpy as np
from .contracts import SceneSpec
from .process import run_captured
from .visual_plan import MATH_VISUALS


class VisualRenderError(RuntimeError):
    def __init__(self, beat_id, reason):
        self.beat_id, self.reason = beat_id, reason
        super().__init__(f"Scene {beat_id}: {reason}")


def motion_report(clip, duration):
    """Detect completely static middles; this is not semantic or aesthetic QA."""
    result = run_captured([
        "ffmpeg", "-nostdin", "-v", "error", "-ss", str(duration * .18),
        "-t", str(duration * .70), "-i", str(clip), "-vf",
        "fps=2,scale=160:90,crop=144:64:8:18,format=gray,tblend=all_mode=difference,signalstats,metadata=print:file=-",
        "-an", "-f", "null", "-",
    ], timeout=30)
    if result.returncode:
        raise RuntimeError("Could not inspect visual motion")
    import re
    differences = [float(value) for value in re.findall(r"lavfi.signalstats.YAVG=([0-9.]+)", result.stdout)]
    changed = sum(value > .08 for value in differences)
    report = {"sample_pairs": len(differences), "changed_pairs": changed,
              "mean_difference": round(float(np.mean(differences)), 3) if differences else 0,
              "method": "central_scene_temporal_difference"}
    if not differences or changed < 2:
        raise RuntimeError("The scene stayed static during narration")
    return report


def render_visual(beat, style, duration, directory, *, asset=None, diagram_client=None):
    visual = beat.visual_plan
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    try:
        if visual.kind in MATH_VISUALS:
            from .concept_motion import render_concept
            clip = render_concept(beat, style, duration, directory)
            engine = "manim_concept"
        elif visual.kind == "generated":
            if diagram_client is None:
                raise VisualRenderError(beat.id, "The custom animation provider is unavailable.")
            from .manim_backend import ManimRenderer
            scene = SceneSpec(id=beat.id, title=beat.heading, duration=duration,
                prompt=beat.visual_prompt + "\nNarration: " + beat.narration +
                       "\nVisible actions, in order: " + "; ".join(visual.actions) +
                       "\nAnimate the mechanism throughout the narration. No title cards or bullet lists.")
            clip = ManimRenderer(directory, diagram_client, attempts=2,
                                 allow_fallback=False, vision_repair=False).render(scene, style)
            report = json.loads((directory / beat.id / "report.json").read_text())
            if report[-1].get("fallback"):
                raise VisualRenderError(beat.id, "The custom animation failed. A title-card substitute was not published.")
            engine = "generated_manim"
        else:
            from .lesson_revideo import render_motion
            if visual.kind == "illustration" and asset is None:
                raise VisualRenderError(beat.id, "The approved illustration could not be generated on the studio GPU.")
            if visual.kind in {"image", "cutout"} and asset is None:
                raise VisualRenderError(beat.id, "No suitable licensed image was found for this scene. Choose a more concrete image query or another visual.")
            clip = render_motion(beat, style, duration, directory, asset=asset)
            engine = "revideo_" + visual.kind
        motion = motion_report(clip, duration)
        return clip, engine, motion
    except VisualRenderError:
        raise
    except Exception as exc:
        (directory / "visual-failure.json").write_text(json.dumps({
            "beat": beat.id, "kind": visual.kind, "exception_type": type(exc).__name__,
        }))
        raise VisualRenderError(beat.id, "The requested animation did not pass rendering and motion checks. No slide substitute was published.") from exc
