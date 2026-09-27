import json
import logging
from pathlib import Path
from django.conf import settings
from django.utils import timezone
from cinetra.cli import digest, render_job
from cinetra.contracts import SceneSpec, StyleContract, Storyboard
from cinetra.education import LessonPlan
from cinetra.education_media import render_lesson
from cinetra.asset_staging import staged_assets
from cinetra.nim import NIMClient
from cinetra.visual_runtime import VisualRenderError
from .models import VideoJob
from .library import make_thumbnail

logger = logging.getLogger(__name__)


def make_board(data):
    sizes = {"landscape": (1280, 720), "portrait": (720, 1280), "square": (720, 720)}
    themes = {
        "midnight": ("#101827", "#F3F7FF", "#55DDCC"),
        "paper": ("#F3F0E8", "#172822", "#28725E"),
        "plum": ("#241B30", "#FFF5EB", "#FFB99B"),
    }
    w, h = sizes[data["format"]]
    bg, fg, accent = themes[data["theme"]]
    scenes = [
        SceneSpec(
            id="scene-01",
            title=data["title"],
            prompt=data["prompt"],
            duration=data["duration"],
            mode=data["mode"],
        )
    ]
    if data.get("outro"):
        scenes.append(
            SceneSpec(
                id="scene-02",
                title=data["title"],
                prompt="A closing title with an animated progress line.",
                duration=3,
                backend="revideo",
                mode="template",
            )
        )
    return Storyboard(
        style=StyleContract(
            width=w, height=h, background=bg, foreground=fg, accent=accent
        ),
        scenes=tuple(scenes),
    )


def job_directory(job):
    return settings.DATA_DIR / "web_jobs" / str(job.id)


def execute_job(job):
    """Called only by the single durable queue worker, never inside an HTTP request."""
    try:
        education = job.storyboard.get("kind") == "education"
        board = LessonPlan.model_validate(job.storyboard) if education else Storyboard.model_validate(job.storyboard)
        if not job.approved_at or job.approval_hash != digest(board):
            raise ValueError("The storyboard approval does not match.")
        root = job_directory(job)
        root.mkdir(parents=True, exist_ok=True)
        run = root / f"run-{job.attempts}"
        run.mkdir()
        (run / "storyboard.json").write_text(board.model_dump_json(indent=2))
        (run / "approval.json").write_text(
            json.dumps(
                {
                    "sha256": job.approval_hash,
                    "approved_at": job.approved_at.isoformat(),
                }
            )
        )

        def progress(index, total, label):
            VideoJob.objects.filter(pk=job.pk).update(
                progress=5 + int(index / (total + 1) * 85),
                stage=label,
                updated_at=timezone.now(),
            )

        if education:
            try:
                needs_generation = any(
                    beat.visual_plan.kind == "generated" if beat.visual_plan else beat.renderer == "manim"
                    for beat in board.beats
                )
                diagram_client = (NIMClient(max_calls=8, timeout=45, planning=True, max_attempts=1)
                                  if needs_generation else None)
            except RuntimeError:
                diagram_client = None
            cached_images = staged_assets(board, root, job.approval_hash) if board.schema_version >= 3 else None
            if board.schema_version >= 3 and cached_images is None and any(
                beat.visual_plan.kind in {"image", "cutout"} for beat in board.beats
            ):
                raise VisualRenderError("images", "The approved image files are missing from staging. No new asset was silently substituted.")
            output = render_lesson(board, run, on_progress=progress, diagram_client=diagram_client,
                                   staged_assets=cached_images)
        else:
            output = render_job(run, max_calls=6, on_progress=progress)
        # Atomic publish: downloads never see a partially encoded file.
        output.replace(root / "output.mp4")
        manifest = json.loads((run / "manifest.json").read_text())
        make_thumbnail(root, manifest)
        fallback_count = manifest.get("manim_fallback_count", 0)
        for p in run.glob("render-*/*/report.json"):
            report = json.loads(p.read_text())
            if isinstance(report, list) and report[-1].get("fallback"):
                fallback_count += 1
        VideoJob.objects.filter(pk=job.pk).update(
            status="complete",
            progress=100,
            stage="Your video is ready.",
            fallback_count=fallback_count,
            llm_calls=manifest["llm_calls"],
            updated_at=timezone.now(),
        )
    except VisualRenderError as exc:
        logger.warning("Required visual failed for job %s scene %s", job.id, exc.beat_id)
        VideoJob.objects.filter(pk=job.pk).update(
            status="failed", stage="An essential visual needs attention.",
            error=str(exc), updated_at=timezone.now(),
        )
    except Exception:
        logger.exception("Render failed for job %s", job.id)
        VideoJob.objects.filter(pk=job.pk).update(
            status="failed",
            stage="We could not finish this render.",
            error="The renderer could not complete this video. You can retry the approved storyboard, or create a simpler version.",
            updated_at=timezone.now(),
        )
