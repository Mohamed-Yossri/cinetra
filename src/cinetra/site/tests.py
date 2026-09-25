import tempfile
from unittest.mock import patch
from pathlib import Path
from django.test import TestCase, Client, override_settings
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from cinetra.cli import digest
from cinetra.contracts import Storyboard
from cinetra.education import LessonPlan
from .models import VideoJob
from .services import make_board, execute_job

DATA = {
    "title": "A test film",
    "prompt": "A circle grows",
    "mode": "template",
    "format": "landscape",
    "duration": 5,
    "theme": "midnight",
    "outro": True,
}


@override_settings(
    STORAGES={
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        }
    },
    SESSION_COOKIE_SECURE=False,
    CSRF_COOKIE_SECURE=False,
)
class StudioTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.override = override_settings(DATA_DIR=Path(self.tmp.name))
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tmp.cleanup)
        self.user = User.objects.create_user(
            "alice@example.com", password="correct horse battery 123"
        )
        self.other = User.objects.create_user(
            "bob@example.com", password="another horse battery 456"
        )

    def project(self):
        return VideoJob.objects.create(
            user=self.user,
            title="Test",
            storyboard=make_board(DATA).model_dump(mode="json"),
        )

    def test_lesson_script_review_edit_approval_and_owner_checks(self):
        script = ("Why does the Moon orbit Earth? Gravity pulls it inward while its motion carries it forward. "
                  "Those two effects curve its path. Imagine swinging a ball on a string. "
                  "The string changes the ball's direction; gravity plays a similar role in space.")
        self.client.force_login(self.user)
        with patch("cinetra.site.views.NIMClient", return_value=None):
            response = self.client.post(reverse("lesson_create"), {
                "title": "The Moon's path", "subject": "orbits", "script": script,
                "density": "accessible", "length": "short",
            })
        self.assertEqual(response.status_code, 302)
        job = VideoJob.objects.get(title="The Moon's path")
        self.assertEqual(job.storyboard["kind"], "education")
        self.assertContains(self.client.get(reverse("job", args=[job.pk])), "Gravity pulls")
        beat = job.storyboard["beats"][0]
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), {
            "narration": beat["narration"] + " This is the edited sentence.",
            "heading": beat["heading"], "visual": "cutout",
            "visual_prompt": "A moving Moon", "search_term": "Moon",
        })
        job.refresh_from_db()
        self.assertEqual(job.storyboard["beats"][0]["visual"], "cutout")
        self.client.post(reverse("approve", args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status, "queued")
        self.assertEqual(job.approval_hash, digest(LessonPlan.model_validate(job.storyboard)))
        self.assertEqual(self.client.post(reverse("edit_beat", args=[job.pk, 0])).status_code, 409)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("manifest", args=[job.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("captions", args=[job.pk])).status_code, 404)

    def test_signup_signin_logout_and_password_hash(self):
        response = self.client.post(
            reverse("signup"),
            {
                "first_name": "Creator",
                "username": "New@Example.com",
                "password1": "uncommon video password 58",
                "password2": "uncommon video password 58",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        u = User.objects.get(username="new@example.com")
        self.assertTrue(u.check_password("uncommon video password 58"))
        self.assertNotEqual(u.password, "uncommon video password 58")
        self.client.post(reverse("signout"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)
        response = self.client.post(
            reverse("signin"),
            {"username": "NEW@example.com", "password": "uncommon video password 58"},
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_duplicate_email_and_bad_password_rejected(self):
        response = self.client.post(
            reverse("signup"),
            {
                "first_name": "Fake",
                "username": "ALICE@example.com",
                "password1": "password",
                "password2": "password",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 2)

    def test_csrf_is_required(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post(reverse("signup"), {}).status_code, 403)
        c.force_login(self.user)
        self.assertEqual(c.post(reverse("create"), DATA).status_code, 403)

    def test_cross_account_access_is_denied(self):
        job = self.project()
        self.client.force_login(self.other)
        for name in ("job", "status", "video", "storyboard"):
            self.assertEqual(
                self.client.get(reverse(name, args=[job.pk])).status_code, 404
            )
        for name in ("approve", "delete", "cancel"):
            self.assertEqual(
                self.client.post(reverse(name, args=[job.pk])).status_code, 404
            )

    def test_draft_requires_approval_and_cannot_be_edited_after(self):
        self.client.force_login(self.user)
        self.client.post(reverse("create"), DATA)
        job = VideoJob.objects.get()
        self.assertEqual(job.status, "draft")
        self.assertIsNone(job.approved_at)
        self.assertEqual(
            self.client.get(reverse("approve", args=[job.pk])).status_code, 405
        )
        self.client.post(
            reverse("edit_scene", args=[job.pk, 0]),
            {"title": "Changed", "prompt": "A moving square"},
        )
        self.client.post(reverse("approve", args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status, "queued")
        self.assertEqual(
            job.approval_hash, digest(Storyboard.model_validate(job.storyboard))
        )
        self.assertEqual(
            self.client.post(
                reverse("edit_scene", args=[job.pk, 0]), {"title": "no", "prompt": "no"}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(reverse("approve", args=[job.pk])).status_code, 409
        )

    def test_cancel_and_delete(self):
        self.client.force_login(self.user)
        job = self.project()
        self.client.post(reverse("approve", args=[job.pk]))
        self.client.post(reverse("cancel", args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status, "cancelled")
        self.client.post(reverse("delete", args=[job.pk]))
        self.assertFalse(VideoJob.objects.exists())

    @override_settings(USER_DAILY_LIMIT=1)
    def test_daily_budget_and_render_attempt_cap(self):
        self.client.force_login(self.user)
        first = self.project()
        self.client.post(reverse("approve", args=[first.pk]))
        other = self.project()
        self.client.post(reverse("approve", args=[other.pk]))
        other.refresh_from_db()
        self.assertEqual(other.status, "draft")
        first.status = "failed"
        first.attempts = 3
        first.save()
        self.client.post(reverse("approve", args=[first.pk]))
        first.refresh_from_db()
        self.assertEqual(first.status, "failed")

    def test_worker_rejects_modified_approved_board(self):
        job = self.project()
        job.approval_hash = "wrong"
        job.approved_at = timezone.now()
        job.status = "rendering"
        job.attempts = 1
        job.save()
        with self.assertLogs("cinetra.site.services", level="ERROR"):
            execute_job(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertFalse(
            (Path(self.tmp.name) / "web_jobs" / str(job.pk) / "output.mp4").exists()
        )

    def test_download_requires_complete_job(self):
        self.client.force_login(self.user)
        job = self.project()
        root = Path(self.tmp.name) / "web_jobs" / str(job.pk)
        root.mkdir(parents=True)
        (root / "output.mp4").write_bytes(b"video")
        self.assertEqual(
            self.client.get(reverse("video", args=[job.pk])).status_code, 404
        )
        job.status = "complete"
        job.save()
        response = self.client.get(reverse("video", args=[job.pk]) + "?download=1")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])

    def test_dashboard_escapes_user_content(self):
        self.client.force_login(self.user)
        job = self.project()
        job.title = "<script>alert(1)</script>"
        job.save()
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")

    @override_settings(USER_DAILY_LIMIT=1)
    def test_deleting_project_does_not_reset_daily_allowance(self):
        self.client.force_login(self.user)
        first = self.project()
        self.client.post(reverse("approve", args=[first.pk]))
        self.client.post(reverse("cancel", args=[first.pk]))
        self.client.post(reverse("delete", args=[first.pk]))
        second = self.project()
        self.client.post(reverse("approve", args=[second.pk]))
        second.refresh_from_db()
        self.assertEqual(second.status, "draft")

    def test_other_lightning_studio_cannot_submit_csrf_protected_forms(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("signin"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("signin"),
            {
                "username": self.user.username,
                "password": "correct horse battery 123",
                "csrfmiddlewaretoken": token,
            },
            HTTP_ORIGIN="https://another-studio.cloudspaces.litng.ai",
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(CSRF_TRUSTED_ORIGINS=["https://my-studio.example.com"])
    def test_exact_configured_https_origin_can_sign_in(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("signin"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("signin"),
            {
                "username": self.user.username,
                "password": "correct horse battery 123",
                "csrfmiddlewaretoken": token,
            },
            HTTP_ORIGIN="https://my-studio.example.com",
        )
        self.assertEqual(response.status_code, 302)
