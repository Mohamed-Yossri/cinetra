"""One private, revision-checked unfinished creation form per account."""

import json
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .lifecycle import job_mutation_lock
from .models import CreationDraft

FIELDS = {"title": 100, "subject": 300, "script": 6000, "mode": 30,
          "audience": 30, "density": 30, "voice": 30,
          "duration_mode": 30, "target_seconds": 10}
DEFAULTS = {"mode": "educational", "audience": "general", "voice": "af_heart",
            "density": "balanced", "length": "standard", "duration_mode": "auto", "target_seconds": 150}


def draft_context(user):
    draft = CreationDraft.objects.filter(user=user).first()
    return {"draft_revision": draft.revision if draft else 0,
            "draft_restored": bool(draft and draft.data),
            "draft_initial": {**DEFAULTS, **(draft.data if draft else {})}}


def consume_draft(request):
    # Called inside the job-creation transaction. A newer draft in another tab
    # survives; a tombstone revision prevents late saves resurrecting this one.
    try:
        revision = int(request.POST.get("draft_revision", ""))
    except (TypeError, ValueError):
        return
    CreationDraft.objects.get_or_create(user=request.user)
    CreationDraft.objects.filter(user=request.user, revision=revision).update(
        data={}, revision=revision + 1, updated_at=timezone.now())


@login_required
@require_POST
def save_draft(request):
    def respond(data, status=200):
        response = JsonResponse(data, status=status)
        response["Cache-Control"] = "private, no-store"
        return response
    if len(request.body) > 40000:
        return respond({"error": "This draft is too large to save."}, 400)
    try:
        body = json.loads(request.body)
        revision, data = body["revision"], body["data"]
        if type(revision) is not int or revision < 0 or not isinstance(data, dict):
            raise ValueError
        if any(key not in FIELDS or not isinstance(value, str) or len(value) > FIELDS[key]
               for key, value in data.items()):
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeError):
        return respond({"error": "Check the draft fields before saving."}, 400)
    with job_mutation_lock():
        draft, _ = CreationDraft.objects.get_or_create(user=request.user)
        if draft.revision != revision:
            # A response may be lost after a successful save. Identical replay
            # is safe, but a conflicting tab cannot overwrite newer wording.
            if draft.data == data:
                return respond({"revision": draft.revision})
            return respond({"error": "A newer draft was saved in another tab or device. Your text here is unchanged."}, 409)
        draft.data, draft.revision = data, draft.revision + 1
        draft.save(update_fields=["data", "revision", "updated_at"])
    return respond({"revision": draft.revision})
