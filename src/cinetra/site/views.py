import hashlib
import json
import logging
import tempfile
import zipfile
import uuid
from copy import deepcopy
from urllib.parse import urlencode
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from cinetra.cli import digest
from cinetra.contracts import Storyboard
from cinetra.education import LessonPlan, plan_lesson, ScriptDraftError, estimated_seconds, TARGET_SECONDS
from cinetra.narrative import NarrativeBrief, MAX_PLANNING_CALLS
from cinetra.visual_plan import VisualPlan
from cinetra.visual_director import VisualPlanningError, recipe_actions
from cinetra.nim import NIMClient, NIMError
from cinetra.tutor import answer_question, scene_markers
from cinetra.asset_staging import AssetStagingError, stage_assets, staged_assets
from cinetra.research import lookup_sources
from .forms import LessonForm, ProjectForm, SigninForm, SignupForm, LESSON_AUDIENCES, LESSON_VOICES
from .lifecycle import job_mutation_lock, serialized_job_mutation, tutor_request_lock
from .models import AuthAttempt, VideoJob, RenderReservation, PlanningReservation, PlanningCall, TutorTurn, TutorReservation
from .services import job_directory, make_board
from .media_response import video_response
from .drafts import draft_context, consume_draft
from .library import chapter_rows, thumbnail_path, thumbnail_ready


logger = logging.getLogger(__name__)

VISUAL_CHOICES = (
    ("scatter", "Animated data and decision boundaries"), ("feature_space", "Feature-space transformation"),
    ("bars", "Animated numerical comparison"), ("orbit", "Orbit and motion"), ("wave", "Propagating wave"),
    ("network", "Connected nodes and moving signals"), ("process", "Objects moving through stages"),
    ("comparison", "Illustrated comparison"), ("image", "Licensed image with motion"),
    ("illustration", "Original illustration with camera motion"),
    ("cutout", "Transparent object animation"), ("kinetic", "Brief animated text"),
    ("generated", "Custom animation (experimental)"),
)

_PLANNING_MESSAGES = {
    "timeout": "AI drafting took too long to respond. Try again, or add your own narration to continue.",
    "rate_limit": "The AI drafting provider's request or credit limit has been reached. Try later, or add your own narration to continue.",
    "authentication": "AI drafting could not connect with this studio's credentials. Ask the studio owner to check them, or add your own narration to continue.",
    "unavailable": "AI drafting is temporarily unavailable. Try again later, or add your own narration to continue.",
    "incomplete": "AI drafting stopped before completing the script. Try again, or add your own narration to continue.",
    "empty": "AI drafting returned no usable script. Try again, or add your own narration to continue.",
    "budget": "AI drafting reached its attempt limit before finishing. Try again later, or add your own narration to continue.",
    "not_configured": "AI drafting is not configured for this studio. Ask the studio owner to configure it, or add your own narration to continue.",
    "invalid_draft": "AI drafting returned a script that could not be used. Try again, or add your own narration to continue.",
    "unexpected": "Something went wrong while preparing your draft. Your choices are saved here; try again, or add your own narration to continue.",
}


def _planning_failure(exc):
    # Provider error strings can contain request content or credentials. Log only
    # a known category and the exception class, never its message or traceback.
    category = exc.category if isinstance(exc, NIMError) else (
        "invalid_draft" if isinstance(exc, ValueError) else "unexpected"
    )
    if category not in _PLANNING_MESSAGES:
        category = "unavailable"
    logger.warning("Video planning failed: category=%s exception=%s", category, type(exc).__name__)
    return _PLANNING_MESSAGES[category]


def auth_limited(request):
    if request.method != "POST":
        return False
    since = timezone.now() - timedelta(minutes=15)
    AuthAttempt.objects.filter(created_at__lt=since).delete()
    ip = request.META.get("REMOTE_ADDR", "unknown")
    key = hashlib.sha256(ip.encode()).hexdigest()
    count = AuthAttempt.objects.filter(key=key, created_at__gte=since).count()
    AuthAttempt.objects.create(key=key)
    return count >= 30


class SigninView(LoginView):
    template_name = "site/auth.html"
    authentication_form = SigninForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if auth_limited(request):
            return render(
                request,
                "site/error.html",
                {
                    "heading": "A short pause",
                    "detail": "Too many sign-in attempts. Try again in 15 minutes.",
                },
                status=429,
            )
        return super().dispatch(request, *args, **kwargs)


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if auth_limited(request):
        return render(
            request,
            "site/error.html",
            {
                "heading": "A short pause",
                "detail": "Too many attempts. Try again in 15 minutes.",
            },
            status=429,
        )
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = form.save()
        except IntegrityError:
            form.add_error("username", "An account already uses this email.")
        else:
            login(request, user)
            messages.success(
                request, "Welcome to Cinetra. Let’s make your first video."
            )
            return redirect("dashboard")
    return render(request, "site/auth.html", {"form": form, "signup": True})


def home(request):
    return render(request, "site/home.html")


def demo(request):
    path = settings.BASE_DIR / "examples/cinetra-explainer-demo.mp4"
    if not path.exists():
        raise Http404
    return video_response(request, path, private=False)


def demo_captions(request):
    path = settings.BASE_DIR / "examples/cinetra-explainer-demo.vtt"
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="text/vtt")


def demo_credits(request):
    path = settings.BASE_DIR / "examples/cinetra-explainer-demo-credits.txt"
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="text/plain; charset=utf-8")


def demo_references(request):
    path = settings.BASE_DIR / "examples/cinetra-explainer-demo-references.txt"
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="text/plain; charset=utf-8")


@login_required
def dashboard(request):
    jobs = request.user.video_jobs.all()
    status = request.GET.get("status", "all")
    if status not in VideoJob.Status.values:
        status = "all"
    filtered = jobs.filter(status=status) if status in VideoJob.Status.values else jobs
    query = request.GET.get("q", "").strip()[:100]
    order = request.GET.get("sort", "newest")
    sorts = {"newest": ("-created_at", "-pk"), "oldest": ("created_at", "pk"), "title": ("title", "pk")}
    if order not in sorts:
        order = "newest"
    if query:
        filtered = filtered.filter(title__icontains=query)
    filtered = filtered.order_by(*sorts[order])
    page = Paginator(filtered, 24).get_page(request.GET.get("page"))
    return render(
        request,
        "site/dashboard.html",
        {
            "jobs": page.object_list,
            "page": page,
            "count": jobs.count(),
            "completed": jobs.filter(status="complete").count(),
            "active": jobs.filter(status__in=["queued", "rendering", "planning_queued", "planning"]).count(),
            "filter": status,
            "query": query, "sort": order, "filtered_count": page.paginator.count,
            "page_query": urlencode({"status": status, "q": query, "sort": order}),
            "filter_query": urlencode({"q": query, "sort": order}),
        },
    )


@login_required
@serialized_job_mutation
def create(request):
    form = ProjectForm(
        request.POST or None,
        initial={
            "mode": "generated",
            "format": "landscape",
            "duration": 5,
            "theme": "midnight",
            "outro": True,
        },
    )
    if request.method == "POST" and form.is_valid():
        board = make_board(form.cleaned_data)
        job = VideoJob.objects.create(
            user=request.user, title=form.cleaned_data["title"],
            storyboard=board.model_dump(mode="json"),
        )
        return redirect("job", pk=job.pk)
    return render(request, "site/create.html", {"form": form})


@login_required
def lesson_create(request):
    draft = draft_context(request.user)
    if request.method == "POST" and "draft_revision" in request.POST:
        try:
            draft["draft_revision"] = max(0, int(request.POST["draft_revision"]))
        except ValueError:
            pass
    form = LessonForm(request.POST or None, initial=draft["draft_initial"])
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if "duration_mode" in request.POST:
            brief = NarrativeBrief.model_validate({key: data[key] for key in NarrativeBrief.model_fields})
            with job_mutation_lock():
                today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
                if PlanningReservation.objects.filter(created_at__gte=today).count() >= settings.WEB_PLANNING_DAILY_LIMIT:
                    form.add_error(None, "Today's shared planning allowance is used. Your idea is kept here; return tomorrow.")
                else:
                    with transaction.atomic():
                        PlanningReservation.objects.create(user=request.user)
                        job = VideoJob.objects.create(user=request.user, title=brief.title,
                            storyboard={"kind": "education", "mode": brief.mode, "beats": []},
                            status="planning_queued", planning_request=brief.model_dump(mode="json"),
                            stage="Waiting to plan your explanation…")
                        consume_draft(request)
                    return redirect("job", pk=job.pk)
            return render(request, "site/lesson_create.html", {"form": form, **draft})
        # Forms opened before this redesign still use the former bounded path.
        try:
            # Script, optional length repair, visuals and optional visual repair
            # share four HTTP attempts, including transport retries. An authored
            # script can still plan deterministically if NIM is unavailable.
            client = NIMClient(max_calls=4, timeout=30, max_elapsed=55,
                               planning=True, max_attempts=2)
        except Exception as exc:
            client = None
            unavailable_message = _planning_failure(exc)
        else:
            unavailable_message = _PLANNING_MESSAGES["not_configured"]
        if client is None and not data["script"]:
            form.add_error(None, unavailable_message)
            return render(request, "site/lesson_create.html", {"form": form, **draft})
        if client is not None:
            # Reserve before any HTTP attempt, including failed planning.
            # Draft deletion cannot restore this daily credit allowance.
            with job_mutation_lock():
                today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
                reservations = PlanningReservation.objects.filter(created_at__gte=today)
                planning_limited = (
                    reservations.count() >= settings.WEB_PLANNING_DAILY_LIMIT
                )
                if not planning_limited:
                    PlanningReservation.objects.create(user=request.user)
            if planning_limited:
                if not data["script"]:
                    form.add_error(None, "Today's AI planning allowance is used. Add your own narration to continue, or return tomorrow.")
                    return render(request, "site/lesson_create.html", {"form": form, **draft})
                client = None
                messages.info(request, "Today's AI planning allowance is used. Your script uses a local visual plan; you can edit it before approval.")
        sources = lookup_sources(data["subject"])
        try:
            plan = plan_lesson(title=data["title"], subject=data["subject"],
                               script=data["script"], density=data["density"],
                               length=data["length"], client=client,
                               mode=data["mode"], audience=data["audience"], voice=data["voice"],
                               sources=tuple(sources), animated=True)
        except (VisualPlanningError, ScriptDraftError) as exc:
            saved = request.POST.copy()
            saved["script"] = exc.script
            form = LessonForm(saved)
            form.is_valid()
            form.add_error(None, str(exc) if isinstance(exc, ScriptDraftError) else "Your narration is saved below, but its visual design is incomplete. Try planning again to design the scenes; no slide-only substitute was created.")
        except Exception as exc:
            form.add_error(None, _planning_failure(exc))
        else:
            with job_mutation_lock():
                job = VideoJob.objects.create(user=request.user, title=data["title"],
                                             storyboard=plan.model_dump(mode="json"))
                return redirect("job", pk=job.pk)
    response = render(request, "site/lesson_create.html", {"form": form, **draft})
    response["Cache-Control"] = "private, no-store"
    return response


def own_job(request, pk):
    return get_object_or_404(VideoJob, pk=pk, user=request.user)


@login_required
def job_detail(request, pk):
    job = own_job(request, pk)
    if job.is_planning:
        return render(request, "site/planning_job.html", {"job": job,
            "outline": job.planning_state.get("outline"), "saved_script": job.planning_state.get("script", job.planning_request.get("script", "")),
            "can_resume": job.planning_attempts < 3 and PlanningCall.objects.filter(job_id=job.pk).count() < MAX_PLANNING_CALLS})
    if job.storyboard.get("kind") == "education":
        credits = job.output_manifest.get("sources", [])
        plan = LessonPlan.model_validate(job.storyboard)
        review_hash = digest(plan)
        predicted = estimated_seconds(sum(len(beat.narration.split()) for beat in plan.beats))
        target_low, target_high = TARGET_SECONDS[plan.length]
        preference = {"auto": "Automatic · fit the explanation", "aim": "Approximate time target", "budget": "Approximate time budget"}.get(plan.duration_mode, plan.length.title())
        mismatch = not target_low <= predicted <= target_high
        if plan.schema_version >= 4:
            mismatch = bool(plan.target_seconds and predicted > plan.target_seconds * (1.15 if plan.duration_mode == "aim" else 1))
        previews = staged_assets(plan, job_directory(job), review_hash) or {}
        return render(request, "site/lesson_job.html", {"job": job, "plan": job.storyboard, "credits": credits,
                                                      "staged_image_ids": tuple(previews),
                                                      "estimated_seconds": predicted,
                                                      "duration_mismatch": mismatch,
                                                      "duration_shortfall": plan.schema_version >= 4 and plan.duration_mode == "aim" and predicted < plan.target_seconds * .8,
                                                      "duration_preference": preference,
                                                      "outline": job.planning_state.get("outline"),
                                                      "has_image_scenes": any(beat.visual_plan and beat.visual_plan.kind in {"image", "cutout"} for beat in plan.beats),
                                                      "tutor_turns": tuple(reversed(list(job.tutor_turns.order_by("-created_at", "-pk")[:20]))) if job.status == "complete" else (),
                                                      "tutor_scenes": scene_markers(plan, job.output_manifest) if job.status == "complete" else [],
                                                      "chapters": chapter_rows(plan, job.output_manifest) if job.status == "complete" else [],
                                                      "audience_label": dict(LESSON_AUDIENCES).get(job.storyboard.get("audience", "general")),
                                                      "voice_label": dict(LESSON_VOICES).get(job.storyboard.get("voice", "af_heart"), "English narrator"),
                                                      "visual_choices": VISUAL_CHOICES,
                                                      "card_scene_count": sum(beat.get("actual_renderer") == "local_card" for beat in job.output_manifest.get("beats", [])),
                                                      "review_hash": review_hash})
    return render(
        request,
        "site/job.html",
        {
            "job": job,
            "board": job.storyboard,
            "review_hash": digest(Storyboard.model_validate(job.storyboard)),
            "uses_ai": any(s["mode"] == "generated" for s in job.storyboard["scenes"]),
        },
    )


@login_required
def asset_preview(request, pk, beat_id):
    job = own_job(request, pk)
    if job.is_planning or job.storyboard.get("kind") != "education":
        raise Http404
    plan = LessonPlan.model_validate(job.storyboard)
    if request.GET.get("v") and request.GET["v"] != digest(plan):
        raise Http404
    images = staged_assets(plan, job_directory(job), digest(plan)) or {}
    if beat_id not in images:
        raise Http404
    path, _ = images[beat_id]
    from PIL import Image
    with Image.open(path) as picture:
        mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(picture.format)
    if mime is None:
        raise Http404
    response = FileResponse(path.open("rb"), content_type=mime)
    # A scene keeps its URL when its reviewed query changes. Never let the
    # browser reuse an earlier draft's photograph for a different approval.
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def check_images(request, pk):
    job = own_job(request, pk)
    if job.status != "draft" or job.storyboard.get("kind") != "education":
        return HttpResponse("Only an educational draft can preview images.", status=409)
    plan = LessonPlan.model_validate(job.storyboard)
    if plan.schema_version < 3:
        return HttpResponse("Only current visual plans can preview images.", status=409)
    try:
        stage_assets(plan, job_directory(job), digest(plan))
    except AssetStagingError as exc:
        messages.error(request, f"Scene {exc.beat_id} has no suitable licensed image. Edit its image query or visual, then check again.")
    except Exception as exc:
        logger.warning("Image preview failed: exception=%s", type(exc).__name__)
        messages.error(request, "The studio could not check these images right now. Try again later.")
    else:
        messages.success(request, "Licensed images are ready. Review the previews below before approving.")
    return redirect("job", pk=pk)


@login_required
@require_POST
@serialized_job_mutation
def edit_scene(request, pk, index):
    job = own_job(request, pk)
    if job.status != "draft" or job.storyboard.get("kind") == "education":
        return HttpResponse("Only an animation draft can be edited here.", status=409)
    board = Storyboard.model_validate(job.storyboard).model_dump(mode="json")
    if index < 0 or index >= len(board["scenes"]):
        raise Http404
    board["scenes"][index]["title"] = request.POST.get("title", "").strip()
    board["scenes"][index]["prompt"] = request.POST.get("prompt", "").strip()
    try:
        validated = Storyboard.model_validate(board)
    except ValueError:
        messages.error(
            request, "Enter a title and scene description within the displayed limits."
        )
    else:
        updated = VideoJob.objects.filter(pk=job.pk, status="draft").update(
            storyboard=validated.model_dump(mode="json"), updated_at=timezone.now()
        )
        if updated:
            messages.success(request, "Scene updated.")
        else:
            messages.error(request, "This storyboard has already been approved.")
    return redirect("job", pk=job.pk)


@login_required
@require_POST
@serialized_job_mutation
def edit_beat(request, pk, index):
    job = own_job(request, pk)
    if job.status != "draft" or job.storyboard.get("kind") != "education":
        return HttpResponse("Only a lesson draft can be edited.", status=409)
    plan = LessonPlan.model_validate(job.storyboard).model_dump(mode="json")
    if index < 0 or index >= len(plan["beats"]):
        raise Http404
    beat = plan["beats"][index]
    previous_narration = beat["narration"]
    if plan["schema_version"] >= 3:
        for field in ("narration", "heading"):
            beat[field] = request.POST.get(field, "").strip()
        raw = beat["visual_plan"]
        raw["kind"] = request.POST.get("recipe", raw["kind"])
        raw["focus"] = request.POST.get("focus", raw["focus"])
        raw["labels"] = [line.strip() for line in request.POST.get("visual_labels", "").splitlines() if line.strip()]
        raw["asset_query"] = request.POST.get("search_term", "").strip()
        raw["image_prompt"] = request.POST.get("image_prompt", raw.get("image_prompt", "")).strip()
        try:
            raw["values"] = [float(value.strip()) for value in request.POST.get("values", "").split(",") if value.strip()]
            if raw["kind"] == "generated":
                raw["actions"] = [line.strip() for line in request.POST.get("actions", "").splitlines() if line.strip()]
                beat["visual_prompt"] = request.POST.get("visual_prompt", "").strip()
            else:
                raw["actions"] = recipe_actions(raw["kind"], raw["focus"])
                beat["visual_prompt"] = ". ".join(raw["actions"])[:300]
            recipe = VisualPlan.model_validate(raw)
            beat["visual_plan"] = recipe.model_dump(mode="json")
            beat["renderer"] = recipe.engine
            beat["visual"] = recipe.kind if recipe.kind in ("image", "cutout") else "diagram"
            beat["search_term"] = recipe.asset_query
            if previous_narration != beat["narration"]:
                beat["source_ids"] = []
            validated = LessonPlan.model_validate(plan)
        except (ValueError, KeyError):
            messages.error(request, "Check the visual recipe, labels, values and narration. Image scenes need a short concrete search query; custom scenes need two to four actions.")
        else:
            VideoJob.objects.filter(pk=job.pk, status="draft").update(storyboard=validated.model_dump(mode="json"), updated_at=timezone.now())
            messages.success(request, "Narration and visual scene updated.")
        return redirect("job", pk=job.pk)
    previous_visual, previous_renderer = beat["visual"], beat["renderer"]
    for field in ("narration", "heading", "visual", "visual_prompt", "search_term"):
        beat[field] = request.POST.get(field, "").strip()
    beat["layout"] = request.POST.get("layout", beat.get("layout", "summary")).strip()
    if "labels" in request.POST:
        beat["labels"] = [line.strip() for line in request.POST["labels"].splitlines() if line.strip()]
    else:
        beat.setdefault("labels", [])
    if len(beat["labels"]) > 4 or any(len(label) > 48 for label in beat["labels"]) or (
        beat["layout"] != "summary" and len(beat["labels"]) < 2
    ) or (beat["layout"] == "summary" and beat["labels"]):
        messages.error(request, "Leave labels empty for a summary. A sequence, comparison or cycle needs two to four labels, each at most 48 characters.")
        return redirect("job", pk=job.pk)
    if beat["layout"] != "summary" or beat["labels"]:
        # New visual fields must be covered by the complete version-2 hash.
        plan["schema_version"] = 2
    if beat["narration"] != previous_narration:
        # References attached to the old narration do not substantiate an edit.
        beat["source_ids"] = []
    if beat["layout"] != "summary":
        beat["visual"] = "diagram"
    other_diagrams = sum(item["renderer"] == "manim" for i, item in enumerate(plan["beats"]) if i != index)
    if beat["visual"] != "diagram" or beat["layout"] != "summary":
        beat["renderer"] = "ffmpeg"
    elif previous_visual == "diagram":
        beat["renderer"] = previous_renderer
    else:
        beat["renderer"] = "manim" if other_diagrams < 2 else "ffmpeg"
    try:
        validated = LessonPlan.model_validate(plan)
    except ValueError:
        messages.error(request, "Check the narration and visual fields, then save again.")
    else:
        if VideoJob.objects.filter(pk=job.pk, status="draft").update(
            storyboard=validated.model_dump(mode="json"), updated_at=timezone.now()
        ):
            messages.success(request, "Beat updated.")
    return redirect("job", pk=job.pk)


@login_required
@require_POST
@serialized_job_mutation
def revise_lesson(request, pk):
    """A revision is a new draft; an existing approval is never reopened."""
    original = own_job(request, pk)
    if (original.status not in ("failed", "cancelled", "complete") or
            original.storyboard.get("kind") != "education" or
            original.storyboard.get("schema_version", 1) < 3):
        return HttpResponse("Only a finished or stopped animated lesson can be revised here.", status=409)
    LessonPlan.model_validate(original.storyboard)
    revision = VideoJob.objects.create(user=request.user, title=original.title,
                                       storyboard=deepcopy(original.storyboard))
    messages.success(request, "A new draft is ready. Edit its scenes, then review and approve the new version.")
    return redirect("job", pk=revision.pk)


@login_required
@require_POST
def approve(request, pk):
    # Resolve exact image bytes before the render reservation. Network work stays
    # outside the mutation lock; the storyboard hash is checked again inside it.
    preview = own_job(request, pk)
    if preview.status in ("draft", "failed", "cancelled") and preview.storyboard.get("kind") == "education":
        preview_plan = LessonPlan.model_validate(preview.storyboard)
        if preview_plan.schema_version >= 3:
            preview_hash = digest(preview_plan)
            if preview.status == "draft" and request.POST.get("review_hash") != preview_hash:
                messages.error(request, "This storyboard changed since you opened it. Review the current version before approving.")
                return redirect("job", pk=pk)
            try:
                if preview.status == "draft":
                    stage_assets(preview_plan, job_directory(preview), preview_hash)
                elif staged_assets(preview_plan, job_directory(preview), preview_hash) is None and any(
                    beat.visual_plan.kind in {"image", "cutout"} for beat in preview_plan.beats
                ):
                    messages.error(request, "The approved image files are missing or damaged. Create an editable revision to select and review images again; retry cannot replace approved images.")
                    return redirect("job", pk=pk)
            except AssetStagingError as exc:
                action = ("Edit that scene's image query or choose another visual before approving."
                          if preview.status == "draft" else
                          "Create an editable revision to change that scene before approving it again.")
                messages.error(request, f"Scene {exc.beat_id} has no suitable licensed image. {action}")
                return redirect("job", pk=pk)
            except Exception as exc:
                logger.warning("Image staging failed: exception=%s", type(exc).__name__)
                messages.error(request, "The studio could not check the required images right now. Try again later.")
                return redirect("job", pk=pk)
    # Serialize quota accounting and approval across HTTP threads/processes on this local installation.
    with job_mutation_lock():
        job = own_job(request, pk)
        if job.status not in ("draft", "failed", "cancelled"):
            return HttpResponse("This job is already approved.", status=409)
        board = LessonPlan.model_validate(job.storyboard) if job.storyboard.get("kind") == "education" else Storyboard.model_validate(job.storyboard)
        board_hash = digest(board)
        if job.status == "draft":
            if request.POST.get("review_hash") != board_hash:
                messages.error(request, "This storyboard changed since you opened it. Review the current version before approving.")
                return redirect("job", pk=job.pk)
            approval_hash, approved_at = board_hash, timezone.now()
        else:
            if not job.approved_at or job.approval_hash != board_hash:
                messages.error(request, "This storyboard no longer matches its approval. Create a new project to review and approve the revised plan.")
                return redirect("job", pk=job.pk)
            # Retrying schedules the original approval; it never creates a new one.
            approval_hash, approved_at = job.approval_hash, job.approved_at
        today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        if job.attempts >= 3:
            messages.error(
                request,
                "This project has reached its three-render limit. Create a revised project to continue.",
            )
        elif (
            RenderReservation.objects.filter(created_at__gte=today).count()
            >= settings.WEB_DAILY_LIMIT
        ):
            messages.error(
                request,
                "The studio has reached its daily render allowance. Please return tomorrow.",
            )
        else:
            with transaction.atomic():
                updated = VideoJob.objects.filter(pk=job.pk, status=job.status).update(
                    status="queued",
                    approval_hash=approval_hash,
                    approved_at=approved_at,
                    progress=0,
                    error="",
                    stage="In the render queue. We’ll take it from here.",
                    updated_at=timezone.now(),
                )
                if updated:
                    RenderReservation.objects.create(user=request.user, job_id=job.pk)
    return redirect("job", pk=job.pk)


@login_required
def status(request, pk):
    job = own_job(request, pk)
    return JsonResponse(
        {
            "status": job.status,
            "label": job.get_status_display(),
            "progress": job.progress,
            "stage": job.stage,
        }
    )


@login_required
@require_POST
@serialized_job_mutation
def cancel(request, pk):
    job = own_job(request, pk)
    if job.status == "planning_queued":
        VideoJob.objects.filter(pk=job.pk, status="planning_queued").update(
            status="planning_stopped", stage="Planning cancelled; saved work is kept.", updated_at=timezone.now())
        return redirect("job", pk=pk)
    if not VideoJob.objects.filter(pk=job.pk, status="queued").update(
        status="cancelled", stage="Removed from the queue.", updated_at=timezone.now()
    ):
        messages.error(
            request,
            "Only a queued render can be cancelled. A running render will finish automatically.",
        )
    return redirect("job", pk=job.pk)


@login_required
@require_POST
@serialized_job_mutation
def delete(request, pk):
    import shutil

    job = own_job(request, pk)
    if job.is_active:
        messages.error(
            request, "Wait for the render to finish, or cancel it while queued."
        )
        return redirect("job", pk=job.pk)
    shutil.rmtree(job_directory(job), ignore_errors=True)
    job.delete()
    messages.success(request, "Project deleted.")
    return redirect("dashboard")


@login_required
@require_POST
@serialized_job_mutation
def resume_planning(request, pk):
    job = own_job(request, pk)
    if job.status not in ("planning_failed", "planning_stopped"):
        return HttpResponse("Only unfinished planning can resume.", status=409)
    if job.planning_attempts >= 3 or PlanningCall.objects.filter(job_id=job.pk).count() >= MAX_PLANNING_CALLS:
        messages.error(request, "This draft used its planning allowance. Copy the saved narration into a new video to revise it.")
    elif PlanningCall.objects.filter(created_at__gte=timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)).count() >= settings.WEB_PLANNING_REQUEST_LIMIT:
        messages.error(request, "Today's shared writing allowance is used. Your saved progress can resume tomorrow.")
    else:
        VideoJob.objects.filter(pk=job.pk, status=job.status).update(
            status="planning_queued", stage="Waiting to resume saved progress…", error="", updated_at=timezone.now())
    return redirect("job", pk=pk)


@login_required
@require_POST
def ask_tutor(request, pk):
    job = own_job(request, pk)
    wants_json = "application/json" in request.headers.get("Accept", "")

    def respond(payload, status=200):
        if wants_json:
            response = JsonResponse(payload, status=status)
            response["Cache-Control"] = "private, no-store"
            return response
        if "error" in payload:
            messages.error(request, payload["error"])
        return redirect(reverse("job", kwargs={"pk": pk}) + "#tutor")

    if job.status != "complete" or job.storyboard.get("kind") != "education":
        if wants_json:
            return respond({"error": "The tutor is available when this video finishes."}, 409)
        return HttpResponse("The tutor is available after an educational video is complete.", status=409)
    question = request.POST.get("question", "").strip()
    if not 3 <= len(question) <= 500:
        return respond({"error": "Ask a question between 3 and 500 characters."}, 400)
    try:
        request_id = uuid.UUID(request.POST["request_id"]) if request.POST.get("request_id") else None
    except ValueError:
        return respond({"error": "This message could not be identified. Reload and try again."}, 400)
    with tutor_request_lock(job.pk) as acquired:
        if not acquired:
            return respond({"error": "The tutor is still answering in this conversation. Wait a moment, then retry."}, 409)
        if request_id:
            saved = job.tutor_turns.filter(request_id=request_id).first()
            if saved:
                if saved.question != question:
                    return respond({"error": "This message changed. Send it as a new question."}, 409)
                return respond({"id": saved.pk, "question": saved.question, "answer": saved.answer})
        with job_mutation_lock():
            today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
            if TutorReservation.objects.filter(created_at__gte=today).count() >= settings.WEB_TUTOR_DAILY_LIMIT:
                return respond({"error": "The studio's shared tutor allowance is used today. Your question is kept here; try tomorrow."}, 429)
            TutorReservation.objects.create()
        history = list(job.tutor_turns.order_by("-created_at", "-pk")[:4])
        history.reverse()
        try:
            answer = answer_question(LessonPlan.model_validate(job.storyboard), question, history)
            with job_mutation_lock():
                if not VideoJob.objects.filter(pk=job.pk).exists():
                    return respond({"error": "This project has been deleted."}, 404)
                turn = TutorTurn.objects.create(job=job, question=question, answer=answer, request_id=request_id)
        except Exception as exc:
            logger.warning("Tutor request failed: category=%s exception=%s",
                           getattr(exc, "category", "unavailable") if isinstance(exc, NIMError) else "unavailable",
                           type(exc).__name__)
            return respond({"error": "The tutor could not finish this reply. Your question is kept here; try again."}, 503)
        return respond({"id": turn.pk, "question": question, "answer": answer})


@login_required
def thumbnail(request, pk):
    job = own_job(request, pk)
    if not thumbnail_ready(job):
        raise Http404
    response = FileResponse(thumbnail_path(job).open("rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def video(request, pk):
    job = own_job(request, pk)
    path = job_directory(job) / "output.mp4"
    if job.status != "complete" or not path.exists():
        raise Http404
    return video_response(request, path, filename=f"cinetra-{job.id}.mp4")


@login_required
def storyboard(request, pk):
    job = own_job(request, pk)
    response = HttpResponse(
        json.dumps(job.storyboard, indent=2), content_type="application/json"
    )
    response["Content-Disposition"] = 'attachment; filename="storyboard.json"'
    return response


@login_required
def captions(request, pk):
    job = own_job(request, pk)
    path = job_directory(job) / f"run-{job.attempts}" / "captions.srt"
    if job.status != "complete" or not path.exists():
        raise Http404
    return FileResponse(path.open("rb"), as_attachment=True, filename="captions.srt", content_type="application/x-subrip")


@login_required
def captions_vtt(request, pk):
    job = own_job(request, pk)
    path = job_directory(job) / f"run-{job.attempts}" / "captions.vtt"
    if job.status != "complete" or not path.exists():
        raise Http404
    response = FileResponse(path.open("rb"), content_type="text/vtt")
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def manifest(request, pk):
    job = own_job(request, pk)
    path = job_directory(job) / f"run-{job.attempts}" / "manifest.json"
    if job.status != "complete" or not path.exists():
        raise Http404
    return FileResponse(path.open("rb"), as_attachment=True, filename="manifest.json", content_type="application/json")


@login_required
def download_bundle(request, pk):
    job = own_job(request, pk)
    root = job_directory(job)
    video_path = root / "output.mp4"
    if job.status != "complete" or not video_path.is_file():
        raise Http404
    run = root / f"run-{job.attempts}"
    bundle = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.write(video_path, "video.mp4")
            for filename in ("captions.srt", "captions.vtt", "credits.txt", "references.txt", "manifest.json"):
                path = run / filename
                if path.is_file():
                    archive.write(path, filename)
        bundle.seek(0)
        response = FileResponse(bundle, as_attachment=True, filename=f"cinetra-{job.pk}.zip", content_type="application/zip")
        response["Cache-Control"] = "private, no-store"
        return response
    except BaseException:
        bundle.close()
        raise
