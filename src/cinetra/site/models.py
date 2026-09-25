import uuid
from django.conf import settings
from django.db import models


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
        if self.storyboard.get("kind") == "education":
            return sum(len(beat["narration"].split()) for beat in self.storyboard["beats"]) / 2.5
        return sum(s["duration"] for s in self.storyboard["scenes"])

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
