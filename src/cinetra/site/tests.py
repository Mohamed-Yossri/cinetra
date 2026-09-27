import tempfile
import io
import json
import zipfile
from unittest.mock import patch
from pathlib import Path
from django.test import TestCase, Client, override_settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from cinetra.cli import digest
from cinetra.contracts import Storyboard
from cinetra.education import LessonPlan, plan_lesson, split_script
from cinetra.nim import NIMError
from .models import VideoJob, PlanningReservation, RenderReservation, TutorTurn, TutorReservation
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
        source_lookup_patch = patch("cinetra.site.views.lookup_sources", return_value=())
        self.source_lookup = source_lookup_patch.start()
        self.addCleanup(source_lookup_patch.stop)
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

    def lesson_project(self, *, script=None, animated=False):
        plan = plan_lesson(
            title="The Moon's path", subject="orbits", density="accessible", length="short",
            script=script or "Gravity pulls the Moon inward while its motion carries it forward. These two effects curve its path around Earth instead of letting it travel away in a straight line.",
            animated=animated,
        )
        return VideoJob.objects.create(user=self.user, title=plan.title,
                                       storyboard=plan.model_dump(mode="json"))

    def approve(self, job):
        job.refresh_from_db()
        contract = LessonPlan if job.storyboard.get("kind") == "education" else Storyboard
        return self.client.post(reverse("approve", args=[job.pk]), {
            "review_hash": digest(contract.model_validate(job.storyboard)),
        })

    def test_approval_requires_the_version_that_was_reviewed(self):
        self.client.force_login(self.user)
        job = self.project()
        reviewed_hash = digest(Storyboard.model_validate(job.storyboard))
        self.client.post(reverse("edit_scene", args=[job.pk, 0]), {
            "title": "A revised scene", "prompt": "A square moves across the screen",
        })
        self.client.post(reverse("approve", args=[job.pk]), {"review_hash": reviewed_hash})
        job.refresh_from_db()
        self.assertEqual(job.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.approve(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "queued")

    def test_retry_keeps_original_approval_and_rejects_changed_storyboard(self):
        self.client.force_login(self.user)
        job = self.project()
        self.approve(job)
        job.refresh_from_db()
        original_hash, original_time = job.approval_hash, job.approved_at
        self.client.post(reverse("cancel", args=[job.pk]))
        self.approve(job)
        job.refresh_from_db()
        self.assertEqual((job.approval_hash, job.approved_at), (original_hash, original_time))
        self.client.post(reverse("cancel", args=[job.pk]))
        job.refresh_from_db()
        job.storyboard["scenes"][0]["title"] = "Changed after approval"
        job.save(update_fields=["storyboard"])
        self.approve(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "cancelled")
        self.assertEqual((job.approval_hash, job.approved_at), (original_hash, original_time))
        self.assertEqual(RenderReservation.objects.count(), 2)

    @override_settings(WEB_PLANNING_DAILY_LIMIT=1)
    def test_planning_allowance_survives_deleted_drafts_and_uses_local_script_fallback(self):
        self.client.force_login(self.user)
        data = {
            "title": "The Moon's path", "subject": "orbits",
            "script": "Gravity pulls the Moon inward while its motion carries it forward. These two effects curve its path around Earth instead of letting it travel away in a straight line.",
            "density": "accessible", "length": "short",
        }
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = RuntimeError("Planner unavailable")
            self.assertEqual(self.client.post(reverse("lesson_create"), data).status_code, 302)
            first = VideoJob.objects.get()
            self.client.post(reverse("delete", args=[first.pk]))
            self.assertEqual(self.client.post(reverse("lesson_create"), data).status_code, 302)
            self.assertEqual(client_type.return_value.complete.call_count, 1)
            self.assertEqual(PlanningReservation.objects.count(), 1)
            self.assertEqual(VideoJob.objects.count(), 1)
            response = self.client.post(reverse("lesson_create"), {**data, "script": ""})
            self.assertContains(response, "AI planning allowance is used")
            self.assertEqual(client_type.return_value.complete.call_count, 1)

    @override_settings(WEB_PLANNING_DAILY_LIMIT=1)
    def test_failed_planning_reserves_studio_allowance_before_request(self):
        data = {"title": "The Moon", "subject": "orbits", "script": "", "density": "accessible", "length": "short"}
        self.client.force_login(self.user)
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = NIMError("unavailable")
            self.client.post(reverse("lesson_create"), data)
            self.assertEqual(PlanningReservation.objects.count(), 1)
            self.assertEqual(VideoJob.objects.count(), 0)
            self.client.force_login(self.other)
            response = self.client.post(reverse("lesson_create"), data)
            self.assertContains(response, "AI planning allowance is used")
            self.assertEqual(client_type.return_value.complete.call_count, 1)

    def test_authored_script_without_ai_does_not_reserve_planning_credit(self):
        self.client.force_login(self.user)
        with patch("cinetra.site.views.NIMClient", side_effect=NIMError("not_configured")):
            self.client.post(reverse("lesson_create"), {
                "title": "The Moon", "subject": "orbits", "density": "accessible", "length": "short",
                "script": "Gravity pulls the Moon inward while its motion carries it forward. These two effects curve its path around Earth instead of letting it travel away in a straight line.",
            })
        self.assertEqual(PlanningReservation.objects.count(), 0)
        self.assertEqual(VideoJob.objects.count(), 1)

    def test_idea_only_draft_uses_planning_configuration_and_preserves_controls(self):
        self.client.force_login(self.user)
        narration = (
            "How can a support vector machine separate two groups? It chooses a boundary "
            "with a wide margin between the nearest examples. Those nearest examples are "
            "the support vectors that determine the boundary."
        )
        narration = " ".join([narration] * 10)
        data = {
            "title": "SVM", "subject": "how svm works in machine learning", "script": "",
            "mode": "fun", "audience": "beginners", "density": "detailed",
            "length": "standard", "voice": "am_michael",
        }
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = [json.dumps({"script": narration}), "{}"]
            response = self.client.post(reverse("lesson_create"), data)
            client_type.assert_called_once_with(max_calls=4, timeout=30, max_elapsed=55,
                                                planning=True, max_attempts=2)
            self.assertEqual(client_type.return_value.complete.call_count, 2)
        job = VideoJob.objects.get()
        self.assertRedirects(response, reverse("job", args=[job.pk]))
        plan = LessonPlan.model_validate(job.storyboard)
        self.assertEqual(plan.schema_version, 3)
        self.assertTrue(all(beat.visual_plan.kind == "scatter" for beat in plan.beats))
        self.assertTrue(all(beat.renderer == "manim" for beat in plan.beats))
        self.assertEqual(" ".join(beat.narration for beat in plan.beats), narration)
        for field in ("mode", "audience", "density", "length", "voice"):
            self.assertEqual(getattr(plan, field), data[field])
        self.assertEqual(job.status, "draft")
        self.assertFalse(job.approval_hash)
        self.assertEqual(PlanningReservation.objects.count(), 1)
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.source_lookup.assert_called_once_with(data["subject"])

    @override_settings(USER_PLANNING_DAILY_LIMIT=20, WEB_PLANNING_DAILY_LIMIT=20)
    def test_planning_failures_are_specific_private_and_preserve_form(self):
        self.client.force_login(self.user)
        data = {
            "title": "SVM", "subject": "how svm works in machine learning", "script": "",
            "mode": "educational", "audience": "advanced", "density": "detailed",
            "length": "deep", "voice": "af_bella",
        }
        cases = {
            "timeout": "AI drafting took too long",
            "rate_limit": "request or credit limit",
            "authentication": "studio&#x27;s credentials",
            "unavailable": "AI drafting is temporarily unavailable",
            "incomplete": "stopped before completing the script",
            "empty": "returned no usable script",
            "budget": "reached its attempt limit",
        }
        secret = "private-provider-payload-secret"
        for category, expected in cases.items():
            with self.subTest(category=category):
                error = NIMError(category)
                error.args = (secret,)
                with patch("cinetra.site.views.NIMClient") as client_type:
                    client_type.return_value.complete.side_effect = error
                    with self.assertLogs("cinetra.site.views", level="WARNING") as logs:
                        response = self.client.post(reverse("lesson_create"), data)
                self.assertContains(response, expected)
                self.assertNotContains(response, secret)
                self.assertEqual(dict(response.context["form"].data.items()), data)
                self.assertEqual(logs.output, [
                    f"WARNING:cinetra.site.views:Video planning failed: category={category} exception=NIMError"
                ])
        self.assertEqual(VideoJob.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), len(cases))

    def test_unconfigured_idea_drafting_stops_before_lookup_or_reservation(self):
        self.client.force_login(self.user)
        data = {"title": "SVM", "subject": "support vector machines", "script": "", "length": "short"}
        with patch("cinetra.site.views.NIMClient", side_effect=NIMError("not_configured")):
            with self.assertLogs("cinetra.site.views", level="WARNING") as logs:
                response = self.client.post(reverse("lesson_create"), data)
        self.assertContains(response, "AI drafting is not configured for this studio")
        self.assertEqual(response.context["form"]["subject"].value(), data["subject"])
        self.source_lookup.assert_not_called()
        self.assertEqual(PlanningReservation.objects.count(), 0)
        self.assertEqual(VideoJob.objects.count(), 0)
        self.assertIn("category=not_configured exception=NIMError", logs.output[0])

    @override_settings(USER_PLANNING_DAILY_LIMIT=20, WEB_PLANNING_DAILY_LIMIT=20)
    def test_invalid_and_unexpected_drafts_log_no_exception_details(self):
        self.client.force_login(self.user)
        data = {"title": "SVM", "subject": "support vector machines", "script": "", "length": "short"}
        secret = "private-narration-or-provider-credential"
        for exception, category, message in (
            (ValueError(secret), "invalid_draft", "returned a script that could not be used"),
            (RuntimeError(secret), "unexpected", "Something went wrong while preparing your draft"),
        ):
            with self.subTest(category=category):
                with patch("cinetra.site.views.NIMClient"):
                    with patch("cinetra.site.views.plan_lesson", side_effect=exception):
                        with self.assertLogs("cinetra.site.views", level="WARNING") as logs:
                            response = self.client.post(reverse("lesson_create"), data)
                self.assertContains(response, message)
                self.assertNotContains(response, secret)
                self.assertEqual(logs.output, [
                    "WARNING:cinetra.site.views:Video planning failed: "
                    f"category={category} exception={type(exception).__name__}"
                ])
        self.assertEqual(PlanningReservation.objects.count(), 2)
        self.assertEqual(VideoJob.objects.count(), 0)

    def test_authored_script_survives_provider_timeout(self):
        self.client.force_login(self.user)
        narration = (
            "A support vector machine chooses a boundary with a wide margin between "
            "the nearest examples. Those nearest examples are called support vectors "
            "and help determine the boundary between the two groups."
        )
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = NIMError("timeout")
            response = self.client.post(reverse("lesson_create"), {
                "title": "SVM", "subject": "support vector machines", "script": narration, "length": "short",
            })
            self.assertEqual(client_type.return_value.complete.call_count, 1)
        self.assertEqual(response.status_code, 302)
        plan = LessonPlan.model_validate(VideoJob.objects.get().storyboard)
        self.assertEqual(" ".join(beat.narration for beat in plan.beats), narration)
        self.assertEqual(PlanningReservation.objects.count(), 1)

    def test_too_short_long_video_draft_is_saved_without_creating_or_approving_job(self):
        self.client.force_login(self.user)
        narration = "A support vector machine separates labeled examples with a wide margin."
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.return_value = json.dumps({"script": narration})
            response = self.client.post(reverse("lesson_create"), {
                "title": "SVM", "subject": "support vector machines", "script": "", "length": "deep",
            })
            self.assertEqual(client_type.return_value.complete.call_count, 2)
        self.assertContains(response, "650–780 words")
        self.assertEqual(response.context["form"]["script"].value(), narration)
        self.assertEqual(VideoJob.objects.count(), 0)
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), 1)

    def test_incomplete_visual_design_preserves_generated_script_without_creating_slides(self):
        self.client.force_login(self.user)
        narration = (
            "A community archive preserves letters and photographs from local families. "
            "Volunteers describe each collection, record its provenance, and help visitors "
            "understand how the material connects to the history of their town."
        )
        narration = " ".join([narration] * 4)
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = [json.dumps({"script": narration}), "{}"]
            response = self.client.post(reverse("lesson_create"), {
                "title": "Our archive", "subject": "community archives", "script": "",
                "mode": "fun", "audience": "beginners", "length": "short",
            })
        self.assertContains(response, "visual design is incomplete")
        self.assertContains(response, "no slide-only substitute was created")
        self.assertEqual(response.context["form"]["script"].value(), narration)
        self.assertEqual(response.context["form"]["mode"].value(), "fun")
        self.assertEqual(VideoJob.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), 1)
        self.assertEqual(RenderReservation.objects.count(), 0)

    def test_idea_only_submission_creates_reviewable_motion_plan_from_complete_response(self):
        self.client.force_login(self.user)
        narration = (
            "A community archive preserves letters and photographs from local families. "
            "Volunteers describe each collection, record its provenance, and help visitors "
            "understand how the material connects to the history of their town."
        )
        narration = " ".join([narration] * 4)
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = [
                json.dumps({"script": narration}),
                json.dumps({"beats": [{"heading": "Explore the archive", "visual_plan": {
                    "kind": "image", "asset_query": "archive letters photographs"}} for _ in split_script(narration)]}),
            ]
            response = self.client.post(reverse("lesson_create"), {
                "title": "Our archive", "subject": "community archives", "script": "", "length": "short",
            })
        self.assertEqual(response.status_code, 302)
        job = VideoJob.objects.get()
        plan = LessonPlan.model_validate(job.storyboard)
        self.assertEqual(plan.schema_version, 3)
        self.assertEqual(" ".join(beat.narration for beat in plan.beats), narration)
        self.assertEqual(plan.beats[0].visual_plan.kind, "image")
        self.assertEqual(plan.beats[0].renderer, "revideo")
        self.assertEqual(job.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), 0)

    def test_idea_only_submission_repairs_missing_visual_response(self):
        self.client.force_login(self.user)
        narration = (
            "A community archive preserves letters and photographs from local families. "
            "Volunteers describe each collection, record its provenance, and help visitors "
            "understand how the material connects to the history of their town."
        )
        narration = " ".join([narration] * 4)
        with patch("cinetra.site.views.NIMClient") as client_type:
            client_type.return_value.complete.side_effect = [
                json.dumps({"script": narration}), "{}",
                json.dumps({"beats": [{"index": index + 1, "visual_plan": {
                    "kind": "image", "asset_query": "archive letters photographs"}} for index in range(len(split_script(narration)))]}),
            ]
            response = self.client.post(reverse("lesson_create"), {
                "title": "Our archive", "subject": "community archives", "script": "", "length": "short",
            })
            self.assertEqual(client_type.return_value.complete.call_count, 3)
        self.assertEqual(response.status_code, 302)
        plan = LessonPlan.model_validate(VideoJob.objects.get().storyboard)
        self.assertEqual(" ".join(beat.narration for beat in plan.beats), narration)
        self.assertEqual(plan.beats[0].visual_plan.kind, "image")

    def test_unknown_authored_visual_without_provider_is_retained_for_review(self):
        self.client.force_login(self.user)
        narration = (
            "A community archive preserves letters and photographs from local families. "
            "Volunteers describe each collection and help visitors explore the history of their town."
        )
        with patch("cinetra.site.views.NIMClient", side_effect=NIMError("not_configured")):
            response = self.client.post(reverse("lesson_create"), {
                "title": "Our archive", "subject": "community archives", "script": narration, "length": "short",
            })
        self.assertContains(response, "visual design is incomplete")
        self.assertEqual(response.context["form"]["script"].value(), narration)
        self.assertEqual(VideoJob.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), 0)

    def test_failed_visual_can_be_revised_without_reopening_its_approval(self):
        self.client.force_login(self.user)
        original = self.lesson_project(animated=True)
        self.approve(original)
        original.refresh_from_db()
        original.status, original.attempts = "failed", 1
        original.save(update_fields=["status", "attempts"])
        frozen = (original.storyboard, original.approval_hash, original.approved_at)
        reservations = RenderReservation.objects.count()
        response = self.client.post(reverse("revise_lesson", args=[original.pk]))
        revision = VideoJob.objects.exclude(pk=original.pk).get()
        self.assertRedirects(response, reverse("job", args=[revision.pk]))
        self.assertEqual(revision.storyboard, original.storyboard)
        self.assertEqual(revision.status, "draft")
        self.assertEqual(revision.attempts, 0)
        self.assertEqual(revision.approval_hash, "")
        self.assertIsNone(revision.approved_at)
        self.assertEqual(PlanningReservation.objects.count(), 0)
        self.assertEqual(RenderReservation.objects.count(), reservations)
        current = revision.storyboard["beats"][0]
        self.client.post(reverse("edit_beat", args=[revision.pk, 0]), {
            "heading": "A revised orbital explanation", "narration": current["narration"],
            "recipe": current["visual_plan"]["kind"], "focus": current["visual_plan"]["focus"],
            "visual_labels": "\n".join(current["visual_plan"]["labels"]), "values": "", "search_term": "",
        })
        revision.refresh_from_db()
        self.assertNotEqual(revision.storyboard, original.storyboard)
        self.client.post(reverse("approve", args=[revision.pk]), {"review_hash": frozen[1]})
        revision.refresh_from_db()
        self.assertEqual(revision.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), reservations)
        self.approve(revision)
        revision.refresh_from_db()
        self.assertEqual(revision.status, "queued")
        original.refresh_from_db()
        self.assertEqual((original.storyboard, original.approval_hash, original.approved_at), frozen)
        self.assertEqual(original.status, "failed")

    def test_revision_requires_owner_post_login_and_csrf(self):
        original = self.lesson_project(animated=True)
        original.status = "failed"
        original.save(update_fields=["status"])
        url = reverse("revise_lesson", args=[original.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        self.assertEqual(csrf_client.post(url).status_code, 403)
        csrf_client.get(reverse("job", args=[original.pk]))
        response = csrf_client.post(url, {"csrfmiddlewaretoken": csrf_client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(VideoJob.objects.count(), 2)

    def test_revision_preserves_complete_output_and_supports_cancelled_jobs(self):
        self.client.force_login(self.user)
        for status in ("complete", "cancelled"):
            with self.subTest(status=status):
                original = self.lesson_project(animated=True)
                original.status, original.attempts = status, 1
                original.approved_at = timezone.now()
                original.approval_hash = digest(LessonPlan.model_validate(original.storyboard))
                original.save()
                output = Path(self.tmp.name) / "web_jobs" / str(original.pk) / "output.mp4"
                output.parent.mkdir(parents=True)
                output.write_bytes(b"existing-private-output")
                self.assertContains(self.client.get(reverse("job", args=[original.pk])), "Edit a new version")
                before = VideoJob.objects.count()
                self.assertEqual(self.client.post(reverse("revise_lesson", args=[original.pk])).status_code, 302)
                self.assertEqual(VideoJob.objects.count(), before + 1)
                self.assertEqual(output.read_bytes(), b"existing-private-output")
                original.refresh_from_db()
                self.assertEqual(original.status, status)
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), 0)

    def test_revision_rejects_active_drafts_and_legacy_plans_without_project_limit(self):
        self.client.force_login(self.user)
        original = self.lesson_project(animated=True)
        for status in ("draft", "queued", "rendering"):
            original.status = status
            original.save(update_fields=["status"])
            self.assertEqual(self.client.post(reverse("revise_lesson", args=[original.pk])).status_code, 409)
        legacy = self.lesson_project()
        legacy.status = "complete"
        legacy.save(update_fields=["status"])
        self.assertEqual(self.client.post(reverse("revise_lesson", args=[legacy.pk])).status_code, 409)
        original.status = "failed"
        original.save(update_fields=["status"])
        VideoJob.objects.bulk_create([VideoJob(user=self.user, title="Archived project", storyboard=original.storyboard)
                                      for _ in range(98)])
        self.assertEqual(self.user.video_jobs.count(), 100)
        response = self.client.post(reverse("revise_lesson", args=[original.pk]), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.redirect_chain), 1)
        self.assertEqual(self.user.video_jobs.count(), 101)
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.assertEqual(PlanningReservation.objects.count(), 0)

    def test_v3_visual_edit_invalidates_stale_review_and_freezes_approved_route(self):
        self.client.force_login(self.user)
        job = self.lesson_project(animated=True)
        self.assertEqual(job.storyboard["schema_version"], 3)
        self.assertTrue(all(item["visual_plan"]["kind"] == "orbit" for item in job.storyboard["beats"]))
        reviewed_hash = digest(LessonPlan.model_validate(job.storyboard))
        beat = job.storyboard["beats"][0]
        data = {
            "heading": beat["heading"], "narration": beat["narration"],
            "recipe": "image", "focus": "reveal", "visual_labels": "Our planet\nThe Moon",
            "search_term": "Earth Moon", "values": "",
        }
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), data)
        job.refresh_from_db()
        changed = job.storyboard["beats"][0]
        self.assertEqual(changed["renderer"], "revideo")
        self.assertEqual(changed["visual_plan"]["kind"], "image")
        self.assertEqual(changed["visual_plan"]["asset_query"], "Earth Moon")
        self.assertNotEqual(digest(LessonPlan.model_validate(job.storyboard)), reviewed_hash)
        review = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(review, "Earth Moon")
        self.assertContains(review, "failed visuals stop the render")
        self.client.post(reverse("approve", args=[job.pk]), {"review_hash": reviewed_hash})
        job.refresh_from_db()
        self.assertEqual(job.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), 0)
        before = job.storyboard
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), {**data, "recipe": "static_card"})
        job.refresh_from_db()
        self.assertEqual(job.storyboard, before)
        with patch("cinetra.site.views.stage_assets", return_value={}):
            self.approve(job)
        job.refresh_from_db()
        frozen_hash, frozen_time = job.approval_hash, job.approved_at
        self.assertEqual(job.status, "queued")
        self.assertEqual(self.client.post(reverse("edit_beat", args=[job.pk, 0]), data).status_code, 409)
        self.client.post(reverse("cancel", args=[job.pk]))
        with patch("cinetra.site.views.stage_assets", return_value={}):
            self.approve(job)
        job.refresh_from_db()
        self.assertEqual((job.approval_hash, job.approved_at), (frozen_hash, frozen_time))
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("edit_beat", args=[job.pk, 0]), data).status_code, 404)

    def test_missing_image_blocks_approval_before_render_reservation(self):
        from cinetra.asset_staging import AssetStagingError

        self.client.force_login(self.user)
        job = self.lesson_project(animated=True)
        beat = job.storyboard["beats"][0]
        beat["visual_plan"] = {"kind": "image", "asset_query": "unavailable subject",
                               "actions": ["Show the image", "Move across the image"]}
        beat["visual"] = "image"
        beat["renderer"] = "revideo"
        job.save(update_fields=["storyboard"])
        with patch("cinetra.site.views.stage_assets", side_effect=AssetStagingError("beat-01")):
            response = self.approve(job)
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.assertContains(self.client.get(reverse("job", args=[job.pk])), "no suitable licensed image")

    def test_staged_image_preview_is_visible_only_to_project_owner(self):
        from PIL import Image

        job = self.lesson_project(animated=True)
        image = Path(self.tmp.name) / "preflight.png"
        Image.new("RGB", (640, 480), "blue").save(image)
        preview = {"beat-01": (image, {"title": "Blue sky"})}
        url = reverse("asset_preview", args=[job.pk, "beat-01"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.user)
        with patch("cinetra.site.views.staged_assets", return_value=preview):
            page = self.client.get(reverse("job", args=[job.pk]))
            self.assertContains(page, url)
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])
        response.close()

    def test_retry_cannot_replace_a_missing_approved_image(self):
        job = self.lesson_project(animated=True)
        beat = job.storyboard["beats"][0]
        beat.update(visual="image", renderer="revideo", visual_plan={"kind": "image", "asset_query": "blue sky",
                    "actions": ["Show the image", "Move across the image"]})
        job.status = "failed"
        job.attempts = 1
        job.approved_at = timezone.now()
        job.approval_hash = digest(LessonPlan.model_validate(job.storyboard))
        job.save()
        self.client.force_login(self.user)
        with patch("cinetra.site.views.stage_assets") as search:
            response = self.client.post(reverse("approve", args=[job.pk]))
            search.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(job.status, "failed")
        self.assertEqual(RenderReservation.objects.count(), 0)

    def test_video_supports_seeking_without_bypassing_ownership(self):
        job = self.project()
        job.status = "complete"
        job.save()
        root = Path(self.tmp.name) / "web_jobs" / str(job.pk)
        root.mkdir(parents=True)
        (root / "output.mp4").write_bytes(b"0123456789")
        url = reverse("video", args=[job.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url, HTTP_RANGE="bytes=2-4").status_code, 404)
        self.client.force_login(self.user)
        for header, expected in (("bytes=2-4", b"234"), ("bytes=7-", b"789"), ("bytes=-3", b"789")):
            response = self.client.get(url, HTTP_RANGE=header)
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response["Accept-Ranges"], "bytes")
            self.assertEqual(int(response["Content-Length"]), len(expected))
            self.assertEqual(b"".join(response.streaming_content), expected)
            response.close()
        response = self.client.get(url, HTTP_RANGE="bytes=50-")
        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], "bytes */10")
        response = self.client.head(url, HTTP_RANGE="bytes=2-4")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Length"], "10")
        self.assertEqual(response.content, b"")
        response = self.client.get(url, HTTP_RANGE="bytes=2-4", HTTP_IF_RANGE='"old-version"')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"0123456789")
        response.close()

    def test_draft_can_check_images_without_approving_or_reserving_render(self):
        self.client.force_login(self.user)
        job = self.lesson_project(animated=True)
        beat = job.storyboard["beats"][0]
        beat["visual_plan"] = {"kind": "image", "asset_query": "blue sky",
                               "actions": ["Show the image", "Move across the image"]}
        beat["visual"] = "image"
        beat["renderer"] = "revideo"
        job.save(update_fields=["storyboard"])
        url = reverse("check_images", args=[job.pk])
        self.assertContains(self.client.get(reverse("job", args=[job.pk])), url)
        with patch("cinetra.site.views.stage_assets", return_value={}) as stage:
            response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(stage.call_count, 1)
        job.refresh_from_db()
        self.assertEqual(job.status, "draft")
        self.assertEqual(RenderReservation.objects.count(), 0)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_worker_never_researches_an_approved_image_when_staging_is_missing(self):
        job = self.lesson_project(animated=True)
        beat = job.storyboard["beats"][0]
        beat["visual_plan"] = {"kind": "image", "asset_query": "blue sky",
                               "actions": ["Show the image", "Move across the image"]}
        beat["visual"] = "image"
        beat["renderer"] = "revideo"
        job.status = "rendering"
        job.attempts = 1
        job.approved_at = timezone.now()
        job.approval_hash = digest(LessonPlan.model_validate(job.storyboard))
        job.save()
        with patch("cinetra.site.services.render_lesson") as render:
            execute_job(job)
            render.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertIn("missing from staging", job.error)

    def test_required_visual_failure_stays_failed_and_does_not_publish_video(self):
        from cinetra.visual_runtime import VisualRenderError

        job = self.lesson_project(animated=True)
        job.status, job.attempts, job.approved_at = "rendering", 1, timezone.now()
        job.approval_hash = digest(LessonPlan.model_validate(job.storyboard))
        job.save()
        with patch("cinetra.site.services.render_lesson", side_effect=VisualRenderError("beat-01", "The required image could not be found.")):
            with patch("cinetra.site.services.NIMClient") as provider:
                with self.assertLogs("cinetra.site.services", level="WARNING"):
                    execute_job(job)
                provider.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        self.assertIn("beat-01", job.error)
        self.assertIn("required image", job.error)
        self.assertFalse((Path(self.tmp.name) / "web_jobs" / str(job.pk) / "output.mp4").exists())

    def test_old_card_export_discloses_lost_visuals(self):
        self.client.force_login(self.user)
        job = self.lesson_project(animated=False)
        job.status, job.attempts = "complete", 1
        job.save()
        run = Path(self.tmp.name) / "web_jobs" / str(job.pk) / "run-1"
        run.mkdir(parents=True)
        (run / "manifest.json").write_text(json.dumps({"beats": [
            {"actual_renderer": "local_card"}, {"actual_renderer": "generated_manim"},
        ]}))
        response = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(response, "This export lost its intended visuals")
        self.assertContains(response, "1 scene used basic fallback cards")

    def test_worker_queues_retry_after_previously_queued_project(self):
        self.client.force_login(self.user)
        first, second = self.project(), self.project()
        self.approve(first)
        self.client.post(reverse("cancel", args=[first.pk]))
        self.approve(second)
        self.approve(first)
        with patch("cinetra.site.management.commands.render_worker.execute_job") as execute:
            call_command("render_worker", once=True)
        self.assertEqual(execute.call_args.args[0].pk, second.pk)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, "queued")
        self.assertEqual(second.attempts, 1)

    def test_third_diagram_can_be_edited_without_exceeding_manim_limit(self):
        self.client.force_login(self.user)
        plan = LessonPlan(
            title="A lesson", subject="Orbits", density="balanced", length="short",
            style=make_board(DATA).style, theme_name="Space lesson",
            beats=tuple({
                "id": f"beat-{index + 1:02d}", "heading": f"Diagram {index + 1}",
                "narration": "Gravity and forward motion together determine how objects move through space.",
                "visual": "diagram", "visual_prompt": "Show a circular orbit",
                "renderer": "manim" if index < 2 else "ffmpeg",
            } for index in range(3)),
        )
        job = VideoJob.objects.create(user=self.user, title=plan.title, storyboard=plan.model_dump(mode="json"))
        self.client.post(reverse("edit_beat", args=[job.pk, 2]), {
            **{key: value for key, value in job.storyboard["beats"][2].items() if key != "visual_plan"},
            "heading": "Edited local diagram",
        })
        job.refresh_from_db()
        self.assertEqual(job.storyboard["beats"][2]["heading"], "Edited local diagram")
        self.assertEqual(job.storyboard["beats"][2]["renderer"], "ffmpeg")
        self.assertEqual(self.client.post(reverse("edit_scene", args=[job.pk, 0])).status_code, 409)

    def test_legacy_lesson_script_review_edit_approval_and_owner_checks(self):
        script = ("Why does the Moon orbit Earth? Gravity pulls it inward while its motion carries it forward. "
                  "Those two effects curve its path. Imagine swinging a ball on a string. "
                  "The string changes the ball's direction; gravity plays a similar role in space.")
        self.client.force_login(self.user)
        job = self.lesson_project(script=script, animated=False)
        self.assertEqual(job.storyboard["schema_version"], 2)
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
        self.approve(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "queued")
        self.assertEqual(job.approval_hash, digest(LessonPlan.model_validate(job.storyboard)))
        self.assertEqual(self.client.post(reverse("edit_beat", args=[job.pk, 0])).status_code, 409)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("manifest", args=[job.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("captions", args=[job.pk])).status_code, 404)

    def test_fun_direction_voice_and_references_appear_before_approval(self):
        self.client.force_login(self.user)
        source = {
            "id": "source-01", "title": "<script>Orbit reference</script>",
            "url": "https://en.wikipedia.org/wiki/Orbit",
            "excerpt": "Gravity and motion determine the path of an orbiting object.",
        }
        self.source_lookup.return_value = (source,)
        with patch("cinetra.site.views.NIMClient", return_value=None):
            response = self.client.post(reverse("lesson_create"), {
                "title": "The Moon's wild ride", "subject": "orbits", "mode": "fun",
                "audience": "advanced", "density": "detailed", "voice": "am_michael", "length": "short",
                "script": "Gravity pulls the Moon inward while its motion carries it forward. These two effects curve its path around Earth instead of letting it travel away in a straight line.",
            })
        self.assertEqual(response.status_code, 302)
        job = VideoJob.objects.get()
        self.assertEqual(job.storyboard["mode"], "fun")
        self.assertEqual(job.storyboard["audience"], "advanced")
        self.assertEqual(job.storyboard["density"], "detailed")
        self.assertEqual(job.storyboard["voice"], "am_michael")
        self.assertEqual(job.storyboard["sources"][0]["id"], "source-01")
        review = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(review, "Fun explainer")
        self.assertContains(review, "Michael")
        self.assertContains(review, "&lt;script&gt;Orbit reference&lt;/script&gt;")
        self.assertNotContains(review, "<script>Orbit reference</script>")
        self.assertNotContains(review, "Manim renderer")
        self.assertContains(review, "does not verify every sentence")

    def test_educational_controls_and_legacy_form_defaults(self):
        self.client.force_login(self.user)
        data = {
            "title": "How orbits work", "subject": "orbits", "length": "short", "density": "detailed",
            "script": "Gravity pulls the Moon inward while its motion carries it forward. These two effects curve its path around Earth instead of letting it travel away in a straight line.",
        }
        with patch("cinetra.site.views.NIMClient", return_value=None):
            self.client.post(reverse("lesson_create"), data)
            self.client.post(reverse("lesson_create"), {**data, "mode": "educational", "audience": "students", "voice": "af_bella"})
        legacy, selected = VideoJob.objects.order_by("created_at")
        self.assertEqual((legacy.storyboard["mode"], legacy.storyboard["audience"], legacy.storyboard["voice"]), ("educational", "general", "af_heart"))
        self.assertEqual((selected.storyboard["audience"], selected.storyboard["density"], selected.storyboard["voice"]), ("students", "detailed", "af_bella"))

    def test_legacy_visual_layout_labels_are_reviewed_and_bound_to_approval(self):
        self.client.force_login(self.user)
        job = self.lesson_project(animated=False)
        self.assertEqual(job.storyboard["schema_version"], 2)
        beat = {key: value for key, value in job.storyboard["beats"][0].items() if key != "visual_plan"}
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), {
            **beat, "visual": "image", "layout": "sequence", "labels": "Gravity\nForward motion\nCurved path",
        })
        job.refresh_from_db()
        self.assertEqual(job.storyboard["beats"][0]["layout"], "sequence")
        self.assertEqual(job.storyboard["beats"][0]["labels"], ["Gravity", "Forward motion", "Curved path"])
        self.assertEqual(job.storyboard["beats"][0]["renderer"], "ffmpeg")
        self.assertEqual(job.storyboard["beats"][0]["visual"], "diagram")
        review = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(review, "Visual structure:</b> Sequence")
        self.assertContains(review, "Curved path")
        original_plan = job.storyboard
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), {
            **beat, "layout": "cycle", "labels": "Only one",
        })
        job.refresh_from_db()
        self.assertEqual(job.storyboard, original_plan)
        self.client.post(reverse("edit_beat", args=[job.pk, 0]), {
            **beat, "layout": "summary", "labels": "A label that would disappear",
        })
        job.refresh_from_db()
        self.assertEqual(job.storyboard, original_plan)
        self.approve(job)
        job.refresh_from_db()
        self.assertEqual(job.approval_hash, digest(LessonPlan.model_validate(job.storyboard)))
        self.assertEqual(self.client.post(reverse("edit_beat", args=[job.pk, 0]), {
            **beat, "layout": "comparison", "labels": "Before\nAfter",
        }).status_code, 409)

    def test_dashboard_pagination_exposes_older_projects(self):
        self.client.force_login(self.user)
        board = make_board(DATA).model_dump(mode="json")
        VideoJob.objects.bulk_create([VideoJob(user=self.user, title=f"Project {i:02d}", storyboard=board) for i in range(61)])
        first = self.client.get(reverse("dashboard"))
        self.assertEqual(len(first.context["jobs"]), 24)
        self.assertEqual(first.context["page"].paginator.num_pages, 3)
        last = self.client.get(reverse("dashboard"), {"page": 3})
        self.assertEqual(len(last.context["jobs"]), 13)
        self.assertContains(last, "Project 00")

    def test_admin_cannot_bypass_job_lifecycle(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)
        job = self.project()
        change_url = reverse("admin:studio_videojob_change", args=[job.pk])
        self.assertEqual(self.client.get(change_url).status_code, 200)
        self.assertEqual(self.client.post(change_url, {
            "status": "queued", "attempts": 0, "user": self.other.pk,
        }).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:studio_videojob_add"), {}).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:studio_videojob_delete", args=[job.pk]), {"post": "yes"}).status_code, 403)
        job.refresh_from_db()
        self.assertEqual((job.status, job.user_id, job.approval_hash), ("draft", self.user.pk, ""))
        self.assertEqual(RenderReservation.objects.count(), 0)

    def test_public_showcase_serves_current_narrated_example_and_captions(self):
        showcase_root = Path(self.tmp.name) / "showcase"
        examples = showcase_root / "examples"
        examples.mkdir(parents=True)
        (examples / "cinetra-explainer-demo.mp4").write_bytes(b"current narrated example")
        (examples / "cinetra-explainer-demo.vtt").write_text("WEBVTT\n\n", encoding="utf-8")
        (examples / "cinetra-explainer-demo-credits.txt").write_text("Original image credit", encoding="utf-8")
        (examples / "cinetra-explainer-demo-references.txt").write_text("SVM reference notes", encoding="utf-8")
        (examples / "cinetra-demo.mp4").write_bytes(b"legacy silent example")
        with override_settings(BASE_DIR=showcase_root):
            video = self.client.get(reverse("demo"))
            captions = self.client.get(reverse("demo_captions"))
            credits = self.client.get(reverse("demo_credits"))
            references = self.client.get(reverse("demo_references"))
            try:
                self.assertEqual(b"".join(video.streaming_content), b"current narrated example")
                self.assertEqual(b"".join(captions.streaming_content), b"WEBVTT\n\n")
                self.assertEqual(b"".join(credits.streaming_content), b"Original image credit")
                self.assertEqual(b"".join(references.streaming_content), b"SVM reference notes")
            finally:
                video.close()
                captions.close()
                credits.close()
                references.close()
            (examples / "cinetra-explainer-demo.vtt").unlink()
            self.assertEqual(self.client.get(reverse("demo_captions")).status_code, 404)
        home = self.client.get(reverse("home"))
        self.assertContains(home, "An SVM explanation")
        self.assertContains(home, 'src="/demo.vtt"')
        self.assertContains(home, 'href="/demo-credits.txt"')
        self.assertNotContains(home, "9-second renderer demo")

    def test_complete_job_displays_measured_duration(self):
        self.client.force_login(self.user)
        job = self.project()
        job.status = "complete"
        job.attempts = 1
        job.save()
        run = Path(self.tmp.name) / "web_jobs" / str(job.pk) / "run-1"
        run.mkdir(parents=True)
        (run / "manifest.json").write_text(json.dumps({"output": {"format": {"duration": "12.34"}}}))
        reloaded = VideoJob.objects.get(pk=job.pk)
        self.assertEqual(reloaded.total_duration, 12.34)
        self.assertContains(self.client.get(reverse("dashboard")), "0:12")

    def test_download_bundle_is_private_complete_and_contains_only_known_files(self):
        self.client.force_login(self.user)
        job = self.project()
        root = Path(self.tmp.name) / "web_jobs" / str(job.pk)
        run = root / "run-1"
        run.mkdir(parents=True)
        (root / "output.mp4").write_bytes(b"small test video")
        (run / "credits.txt").write_text("Image credit")
        (run / "references.txt").write_text("Reference material")
        (run / "captions.srt").write_text("Caption")
        (run / "private-render.log").write_text("Do not export")
        url = reverse("download_bundle", args=[job.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        job.status, job.attempts = "complete", 1
        job.save()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        try:
            with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as bundle:
                self.assertEqual(set(bundle.namelist()), {"video.mp4", "captions.srt", "credits.txt", "references.txt"})
                self.assertEqual(bundle.read("video.mp4"), b"small test video")
        finally:
            response.close()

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
        self.approve(job)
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
            self.approve(job).status_code, 409
        )

    def test_cancel_and_delete(self):
        self.client.force_login(self.user)
        job = self.project()
        self.approve(job)
        self.client.post(reverse("cancel", args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status, "cancelled")
        self.client.post(reverse("delete", args=[job.pk]))
        self.assertFalse(VideoJob.objects.exists())

    def test_dashboard_exposes_owner_only_project_deletion(self):
        self.client.force_login(self.user)
        job = self.project()
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, reverse("delete", args=[job.pk]))
        self.assertContains(page, "Delete project")
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("delete", args=[job.pk])).status_code, 404)
        self.assertTrue(VideoJob.objects.filter(pk=job.pk).exists())

    @override_settings(WEB_DAILY_LIMIT=20)
    def test_account_can_queue_more_than_old_daily_and_active_limits(self):
        self.client.force_login(self.user)
        for _ in range(6):
            job = self.project()
            self.approve(job)
            job.refresh_from_db()
            self.assertEqual(job.status, "queued")
        self.assertEqual(RenderReservation.objects.count(), 6)

    def test_completed_lesson_tutor_is_private_persistent_and_deleted_with_project(self):
        job = self.lesson_project(animated=True)
        job.status = "complete"
        job.save(update_fields=["status"])
        url = reverse("ask_tutor", args=[job.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url, {"question": "Explain gravity more simply"}).status_code, 404)
        self.client.force_login(self.user)
        with patch("cinetra.site.views.answer_question", return_value="Gravity pulls the Moon inward.") as tutor:
            self.assertEqual(self.client.post(url, {"question": "Explain gravity more simply"}).status_code, 302)
            self.assertEqual(tutor.call_count, 1)
        page = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(page, "Gravity pulls the Moon inward.")
        self.assertContains(page, "Explain simply")
        self.assertEqual(TutorTurn.objects.filter(job=job).count(), 1)
        self.client.post(reverse("delete", args=[job.pk]))
        self.assertFalse(TutorTurn.objects.exists())
        self.assertEqual(TutorReservation.objects.count(), 1)

    @override_settings(WEB_TUTOR_DAILY_LIMIT=1)
    def test_tutor_has_shared_credit_cap_and_requires_completed_lesson(self):
        job = self.lesson_project(animated=True)
        self.client.force_login(self.user)
        url = reverse("ask_tutor", args=[job.pk])
        self.assertEqual(self.client.post(url, {"question": "Explain gravity"}).status_code, 409)
        job.status = "complete"
        job.save(update_fields=["status"])
        with patch("cinetra.site.views.answer_question", return_value="An explanation") as tutor:
            self.client.post(url, {"question": "Explain gravity"})
            self.client.post(url, {"question": "Explain it another way"})
            self.assertEqual(tutor.call_count, 1)
        self.assertEqual(TutorTurn.objects.count(), 1)
        self.assertEqual(TutorReservation.objects.count(), 1)

    @override_settings(WEB_DAILY_LIMIT=1)
    def test_daily_budget_and_render_attempt_cap(self):
        self.client.force_login(self.user)
        first = self.project()
        self.approve(first)
        other = self.project()
        self.approve(other)
        other.refresh_from_db()
        self.assertEqual(other.status, "draft")
        first.status = "failed"
        first.attempts = 3
        first.save()
        self.approve(first)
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

    @override_settings(WEB_DAILY_LIMIT=1)
    def test_deleting_project_does_not_reset_daily_allowance(self):
        self.client.force_login(self.user)
        first = self.project()
        self.approve(first)
        self.client.post(reverse("cancel", args=[first.pk]))
        self.client.post(reverse("delete", args=[first.pk]))
        second = self.project()
        self.approve(second)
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
