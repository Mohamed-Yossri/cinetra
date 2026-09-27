import uuid
import json
import math
from django.conf import settings
from django.db import models
from django.utils.functional import cached_property


class VideoJob(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Ready for review"
        QUEUED = "queued", "Queued"
        RENDERING = "rendering", "Rendering"
        COMPLETE = "complete", "Complete"
        FAILED = "failed", "Needs attention"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="video_jobs"
    )
    title = models.CharField(max_length=100)
    storyboard = models.JSONField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    progress = models.PositiveSmallIntegerField(default=0)
    stage = models.CharField(
        max_length=160, default="Review your storyboard before rendering."
    )
    error = models.TextField(blank=True)
    approval_hash = models.CharField(max_length=64, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    fallback_count = models.PositiveSmallIntegerField(default=0)
    llm_calls = models.PositiveSmallIntegerField(default=0)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    @property
    def total_duration(self):
        if self.actual_duration is not None:
            return self.actual_duration
        if self.storyboard.get("kind") == "education":
            return sum(len(beat["narration"].split()) for beat in self.storyboard["beats"]) / 2.5
        return sum(s["duration"] for s in self.storyboard["scenes"])

    @cached_property
    def output_manifest(self):
        if self.status != "complete":
            return {}
        path = settings.DATA_DIR / "web_jobs" / str(self.id) / f"run-{self.attempts}" / "manifest.json"
        try:
            manifest = json.loads(path.read_text())
            return manifest if isinstance(manifest, dict) else {}
        except (OSError, ValueError):
            return {}

    @cached_property
    def actual_duration(self):
        try:
            duration = float(self.output_manifest["output"]["format"]["duration"])
            return duration if math.isfinite(duration) and duration > 0 else None
        except (KeyError, TypeError, ValueError):
            return None

    @property
    def video_type(self):
        if self.storyboard.get("kind") != "education":
            return "Animation"
        return "Fun explainer" if self.storyboard.get("mode") == "fun" else "Educational video"

    @property
    def scene_count(self):
        if self.storyboard.get("kind") == "education":
            return len(self.storyboard["beats"])
        return len(self.storyboard["scenes"])

    @property
    def is_active(self):
        return self.status in ("queued", "rendering")


class AuthAttempt(models.Model):
    key = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class RenderReservation(models.Model):
    """Append-only quota ledger: deleting a project does not restore its allowance."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    job_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class PlanningReservation(models.Model):
    """Reserve a bounded planning request even when no draft is produced."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class TutorTurn(models.Model):
    job = models.ForeignKey(VideoJob, on_delete=models.CASCADE, related_name="tutor_turns")
    question = models.CharField(max_length=500)
    answer = models.TextField(max_length=3000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class TutorReservation(models.Model):
    """Shared free-tier tutor allowance, retained when a project is deleted."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
