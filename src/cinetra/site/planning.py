"""Durable pre-approval writing, with a request ledger independent of retries."""

import logging
from django.conf import settings
from django.utils import timezone
from cinetra.narrative import NarrativeBrief, NarrativeError, MAX_PLANNING_CALLS, build_narrative
from cinetra.nim import NIMClient, NIMError
from cinetra.education import ResearchSource
from cinetra.research import lookup_sources
from .lifecycle import job_mutation_lock
from .models import PlanningCall, VideoJob

logger = logging.getLogger(__name__)


def reserve_call(job_id):
    with job_mutation_lock():
        if not VideoJob.objects.filter(pk=job_id, status="planning").exists():
            raise NarrativeError("Planning is no longer active.")
        if PlanningCall.objects.filter(job_id=job_id).count() >= MAX_PLANNING_CALLS:
            raise NarrativeError("This draft used its planning allowance. Your saved script can be copied into a new video.")
        today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        if PlanningCall.objects.filter(created_at__gte=today).count() >= settings.WEB_PLANNING_REQUEST_LIMIT:
            raise NarrativeError("Today's shared writing allowance is used. Saved progress can resume tomorrow.")
        # Reserve before the HTTP attempt. A crash cannot restore spent credit.
        PlanningCall.objects.create(job_id=job_id)


def execute_planning(job):
    state = dict(job.planning_state)

    def save(current, label):
        if not VideoJob.objects.filter(pk=job.pk, status="planning").update(
                planning_state=current, stage=label, progress=min(90, len(current) * 6), updated_at=timezone.now()):
            raise NarrativeError("Planning is no longer active.")

    try:
        brief = NarrativeBrief.model_validate(job.planning_request)
        if "sources" not in state:
            state["sources"] = [ResearchSource.model_validate(s).model_dump(mode="json") for s in lookup_sources(brief.subject)]
            save(state, "References saved. Choosing the scope…")
        used = PlanningCall.objects.filter(job_id=job.pk).count()
        client = NIMClient(max_calls=max(0, MAX_PLANNING_CALLS - used), timeout=30,
                           max_elapsed=360, planning=True, max_attempts=1,
                           before_request=lambda: reserve_call(job.pk))
        plan = build_narrative(brief, state["sources"], client, state, save)
        with job_mutation_lock():
            VideoJob.objects.filter(pk=job.pk, status="planning").update(
                storyboard=plan.model_dump(mode="json"), status="draft", planning_state=state,
                progress=0, stage="Review the scope, narration and scenes before rendering.", error="",
                updated_at=timezone.now())
    except Exception as exc:
        # Provider responses, prompts and tokens never enter logs or the UI.
        logger.warning("Narrative planning stopped: exception=%s", type(exc).__name__)
        if isinstance(exc, NarrativeError):
            message = str(exc)
        elif isinstance(exc, NIMError):
            message = "The writing service could not finish this step. Your completed sections are saved; resume to continue."
        else:
            message = "The planner could not complete this step. Your completed sections are saved; resume to continue."
        VideoJob.objects.filter(pk=job.pk, status="planning").update(
            status="planning_failed", planning_state=state, error=message,
            stage="Planning paused before storyboard approval.", updated_at=timezone.now())
