import fcntl
import hashlib
import json
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from cinetra.cli import digest
from cinetra.contracts import Storyboard
from cinetra.education import LessonPlan, plan_lesson
from cinetra.nim import NIMClient
from .forms import LessonForm, ProjectForm, SigninForm, SignupForm
from .models import AuthAttempt, VideoJob, RenderReservation
from .services import job_directory, make_board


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
    path = settings.BASE_DIR / "examples/cinetra-demo.mp4"
    if not path.exists():
        raise Http404
    return FileResponse(path.open("rb"), content_type="video/mp4")


@login_required
def dashboard(request):
    jobs = request.user.video_jobs.all()
    status = request.GET.get("status", "all")
    filtered = jobs.filter(status=status) if status in VideoJob.Status.values else jobs
    return render(
        request,
        "site/dashboard.html",
        {
            "jobs": filtered[:60],
            "count": jobs.count(),
            "completed": jobs.filter(status="complete").count(),
            "active": jobs.filter(status__in=["queued", "rendering"]).count(),
            "filter": status,
        },
    )


@login_required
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
        if request.user.video_jobs.count() >= 100:
            form.add_error(
                None,
                "Your studio holds 100 projects. Delete an older project before creating another.",
            )
        else:
            board = make_board(form.cleaned_data)
            job = VideoJob.objects.create(
                user=request.user,
                title=form.cleaned_data["title"],
                storyboard=board.model_dump(mode="json"),
            )
            return redirect("job", pk=job.pk)
    return render(request, "site/create.html", {"form": form})


@login_required
def lesson_create(request):
    form = LessonForm(request.POST or None, initial={"density": "balanced", "length": "standard"})
    if request.method == "POST" and form.is_valid():
        if request.user.video_jobs.count() >= 100:
            form.add_error(None, "Your studio holds 100 projects. Delete an older project first.")
        else:
            data = form.cleaned_data
            try:
                # One or two bounded NIM calls before the approval gate. An authored
                # script can still plan deterministically if NIM is unavailable.
                client = NIMClient(max_calls=3)
            except RuntimeError:
                client = None
            try:
                plan = plan_lesson(title=data["title"], subject=data["subject"],
                                   script=data["script"], density=data["density"],
                                   length=data["length"], client=client)
            except Exception:
                form.add_error(None, "We could not plan this lesson. Try a shorter script or add your own narration.")
            else:
                job = VideoJob.objects.create(user=request.user, title=data["title"],
                                              storyboard=plan.model_dump(mode="json"))
                return redirect("job", pk=job.pk)
    return render(request, "site/lesson_create.html", {"form": form})


def own_job(request, pk):
    return get_object_or_404(VideoJob, pk=pk, user=request.user)


@login_required
def job_detail(request, pk):
    job = own_job(request, pk)
    if job.storyboard.get("kind") == "education":
        manifest_file = job_directory(job) / f"run-{job.attempts}" / "manifest.json"
        credits = json.loads(manifest_file.read_text()).get("sources", []) if job.status == "complete" and manifest_file.exists() else []
        return render(request, "site/lesson_job.html", {"job": job, "plan": job.storyboard, "credits": credits})
    return render(
        request,
        "site/job.html",
        {
            "job": job,
            "board": job.storyboard,
            "uses_ai": any(s["mode"] == "generated" for s in job.storyboard["scenes"]),
        },
    )


@login_required
@require_POST
def edit_scene(request, pk, index):
    job = own_job(request, pk)
    if job.status != "draft":
        return HttpResponse("Only a draft can be edited.", status=409)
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
def edit_beat(request, pk, index):
    job = own_job(request, pk)
    if job.status != "draft" or job.storyboard.get("kind") != "education":
        return HttpResponse("Only a lesson draft can be edited.", status=409)
    plan = LessonPlan.model_validate(job.storyboard).model_dump(mode="json")
    if index < 0 or index >= len(plan["beats"]):
        raise Http404
    beat = plan["beats"][index]
    for field in ("narration", "heading", "visual", "visual_prompt", "search_term"):
        beat[field] = request.POST.get(field, "").strip()
    beat["renderer"] = "manim" if beat["visual"] == "diagram" else "ffmpeg"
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
def approve(request, pk):
    # Serialize quota accounting and approval across HTTP threads/processes on this local installation.
    with (settings.DATA_DIR / "approval.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        job = own_job(request, pk)
        if job.status not in ("draft", "failed", "cancelled"):
            return HttpResponse("This job is already approved.", status=409)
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
        elif (
            RenderReservation.objects.filter(
                user=request.user, created_at__gte=today
            ).count()
            >= settings.USER_DAILY_LIMIT
        ):
            messages.error(
                request,
                "You have used today’s render allowance. Please return tomorrow.",
            )
        elif (
            request.user.video_jobs.filter(status__in=["queued", "rendering"]).count()
            >= 2
        ):
            messages.error(
                request,
                "You already have two videos in progress. Wait for one to finish.",
            )
        else:
            board = LessonPlan.model_validate(job.storyboard) if job.storyboard.get("kind") == "education" else Storyboard.model_validate(job.storyboard)
            with transaction.atomic():
                updated = VideoJob.objects.filter(pk=job.pk, status=job.status).update(
                    status="queued",
                    approval_hash=digest(board),
                    approved_at=timezone.now(),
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
def cancel(request, pk):
    job = own_job(request, pk)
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
def video(request, pk):
    job = own_job(request, pk)
    path = job_directory(job) / "output.mp4"
    if job.status != "complete" or not path.exists():
        raise Http404
    response = FileResponse(
        path.open("rb"),
        content_type="video/mp4",
        as_attachment=request.GET.get("download") == "1",
        filename=f"cinetra-{job.id}.mp4",
    )
    response["Cache-Control"] = "private, no-store"
    return response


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
