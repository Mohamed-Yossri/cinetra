from django.contrib import admin
from .models import VideoJob


@admin.register(VideoJob)
class VideoJobAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "status", "created_at", "llm_calls")
    list_filter = ("status",)
    readonly_fields = tuple(field.name for field in VideoJob._meta.fields)
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        # Operators can inspect jobs, but transitions must use the same
        # ownership, approval and quota checks as the studio.
        return False

    def has_delete_permission(self, request, obj=None):
        return False
