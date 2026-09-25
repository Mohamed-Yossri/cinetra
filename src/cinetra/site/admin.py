from django.contrib import admin
from .models import VideoJob


@admin.register(VideoJob)
class VideoJobAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "status", "created_at", "llm_calls")
    list_filter = ("status",)
    readonly_fields = (
        "storyboard",
        "approval_hash",
        "approved_at",
        "progress",
        "error",
    )
