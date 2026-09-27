"""Private library presentation derived from existing, approved artifacts."""

import logging
import math
import subprocess
import uuid
from pathlib import Path
from django.conf import settings

logger = logging.getLogger(__name__)


def timestamp(seconds):
    seconds = max(0, int(seconds))
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def thumbnail_path(job):
    return settings.DATA_DIR / "web_jobs" / str(job.pk) / "thumbnail.jpg"


def thumbnail_ready(job):
    path = thumbnail_path(job)
    try:
        return job.status == "complete" and path.stat().st_size > 0 and path.stat().st_mtime_ns >= (path.parent / "output.mp4").stat().st_mtime_ns
    except OSError:
        return False


def make_thumbnail(root: Path, manifest: dict):
    """Run in the worker or backfill command, never while serving a request."""
    temporary = root / f"thumbnail-{uuid.uuid4().hex}.jpg"
    try:
        duration = float(manifest.get("output", {}).get("format", {}).get("duration", 0))
        if not math.isfinite(duration) or duration <= 0:
            return False
        offset = min(duration * .15, 30)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "1",
            "-ss", f"{offset:.3f}", "-i", str(root / "output.mp4"), "-an",
            "-vf", "thumbnail=30,scale=640:-2", "-frames:v", "1", "-threads", "1",
            "-q:v", "3", str(temporary)], check=True, timeout=20,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        from PIL import Image
        with Image.open(temporary) as picture:
            picture.verify()
        temporary.replace(root / "thumbnail.jpg")
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("Could not create video thumbnail")
        return False
    finally:
        temporary.unlink(missing_ok=True)


def chapter_rows(plan, manifest):
    """Use only validated measured intervals, retaining untimed narration too."""
    reports = manifest.get("beats", [])
    reports = {item.get("id"): item for item in reports if isinstance(item, dict)} if isinstance(reports, list) else {}
    rows = []
    previous_end = 0
    for number, beat in enumerate(plan.beats, 1):
        report = reports.get(beat.id, {})
        start, duration = report.get("start"), report.get("duration")
        valid = all(type(value) in (int, float) and math.isfinite(value) for value in (start, duration))
        valid = valid and start >= previous_end - .01 and start >= 0 and duration > 0
        end = start + duration if valid else None
        if valid:
            previous_end = end
        rows.append({"number": number, "title": beat.heading, "text": beat.narration,
            "start": start if valid else None, "end": end,
            "time": timestamp(start) if valid else ""})
    return rows
