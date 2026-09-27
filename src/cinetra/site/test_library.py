import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from cinetra.education import plan_lesson
from .library import chapter_rows, make_thumbnail
from .models import CreationDraft, VideoJob, PlanningReservation
from .test_planning import DATA


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class LibraryTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        override = override_settings(DATA_DIR=self.root)
        override.enable(); self.addCleanup(override.disable)
        self.user = User.objects.create_user("creator@example.invalid", password="test password")
        self.other = User.objects.create_user("other@example.invalid", password="test password")
        self.client.force_login(self.user)
        self.plan = plan_lesson(title="Moon orbit", subject="Moon orbit", density="balanced", length="short", animated=True,
            script="Gravity pulls the Moon inward while its motion carries it forward. Together these effects curve its path around the Earth, rather than sending it away along a straight line.")

    def job(self, **kwargs):
        return VideoJob.objects.create(user=kwargs.pop("user", self.user),
            title=kwargs.pop("title", "Moon orbit"), storyboard=self.plan.model_dump(mode="json"), **kwargs)

    def save_draft(self, data, revision=0):
        return self.client.post(reverse("save_creation_draft"), json.dumps({"data": data, "revision": revision}), content_type="application/json")

    def test_search_is_owner_scoped_combines_status_and_sort_and_preserves_pagination(self):
        self.job(user=self.other, title="Moon private")
        for number in range(26): self.job(title=f"Moon {number:02}", status="complete")
        self.job(title="Moon draft")
        response = self.client.get(reverse("dashboard"), {"q": "moon", "status": "complete", "sort": "title", "page": 2})
        self.assertEqual(response.context["filtered_count"], 26)
        self.assertEqual([job.title for job in response.context["jobs"]], ["Moon 24", "Moon 25"])
        self.assertNotContains(response, "Moon private")
        self.assertContains(response, "q=moon&amp;sort=title&amp;page=1")
        empty = self.client.get(reverse("dashboard"), {"q": '<script>alert(1)</script>'})
        self.assertContains(empty, "No projects found.")
        self.assertNotContains(empty, '<script>alert(1)</script>')

    def test_thumbnail_is_private_requires_completed_current_video_and_never_renders_in_http(self):
        job = self.job(status="complete")
        directory = self.root / "web_jobs" / str(job.pk)
        directory.mkdir(parents=True)
        (directory / "output.mp4").write_bytes(b"video")
        (directory / "thumbnail.jpg").write_bytes(b"jpeg")
        url = reverse("thumbnail", args=[job.pk])
        with patch("cinetra.site.library.subprocess.run") as renderer:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Cache-Control"], "private, no-store")
            self.assertEqual(b"".join(response.streaming_content), b"jpeg")
            self.assertContains(self.client.get(reverse("dashboard")), 'class="project-thumbnail"')
            renderer.assert_not_called()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.user)
        job.status = "rendering"; job.save()
        self.assertEqual(self.client.get(url).status_code, 404)
        job.status = "complete"; job.save()
        os.utime(directory / "thumbnail.jpg", (1, 1))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_bad_thumbnail_does_not_replace_existing_thumbnail_or_raise(self):
        (self.root / "thumbnail.jpg").write_bytes(b"old")
        with patch("cinetra.site.library.subprocess.run", side_effect=OSError()):
            self.assertFalse(make_thumbnail(self.root, {"output": {"format": {"duration": "90"}}}))
        self.assertEqual((self.root / "thumbnail.jpg").read_bytes(), b"old")

    def test_chapters_use_measured_times_and_keep_untimed_text(self):
        beat = self.plan.beats[0]
        rows = chapter_rows(self.plan, {"beats": [{"id": beat.id, "start": 12.75, "duration": 30}]})
        self.assertEqual(rows[0]["start"], 12.75)
        self.assertEqual(rows[0]["time"], "0:12")
        self.assertEqual(rows[0]["text"], beat.narration)
        for value in [-1, float("nan"), True, "3"]:
            rows = chapter_rows(self.plan, {"beats": [{"id": beat.id, "start": value, "duration": 30}]})
            self.assertIsNone(rows[0]["start"])
            self.assertEqual(rows[0]["text"], beat.narration)
        self.assertIsNone(chapter_rows(self.plan, {"beats": "malformed"})[0]["start"])

    def test_watch_page_has_transcript_without_altering_plan_or_approval(self):
        job = self.job(status="complete", approval_hash="a" * 64)
        directory = self.root / "web_jobs" / str(job.pk) / "run-0"
        directory.mkdir(parents=True)
        (directory / "manifest.json").write_text(json.dumps({"beats": [{"id": self.plan.beats[0].id, "start": 0, "duration": 30}]}))
        response = self.client.get(reverse("job", args=[job.pk]))
        self.assertContains(response, "Chapters &amp; transcript")
        self.assertContains(response, 'data-seek="0"')
        self.assertContains(response, self.plan.beats[0].narration)
        job.refresh_from_db(); self.assertEqual(job.approval_hash, "a" * 64)

    def test_autosave_restores_across_sessions_and_has_no_planning_side_effect(self):
        data = {**DATA, "target_seconds": "150"}
        response = self.save_draft(data)
        self.assertEqual(response.json()["revision"], 1)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        other_device = Client(); other_device.force_login(self.user)
        page = other_device.get(reverse("lesson_create"))
        self.assertContains(page, "Your saved idea is restored.")
        self.assertEqual(page.context["form"].initial["subject"], data["subject"])
        self.assertFalse(VideoJob.objects.exists())
        self.assertFalse(PlanningReservation.objects.exists())
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("lesson_create")), 'value="SVM"')

    def test_autosave_rejects_conflicting_tab_but_replays_lost_response(self):
        data = {"title": "First version"}
        self.assertEqual(self.save_draft(data).status_code, 200)
        self.assertEqual(self.save_draft(data).json()["revision"], 1)
        self.assertEqual(self.save_draft({"title": "Stale version"}).status_code, 409)
        self.assertEqual(CreationDraft.objects.get().data, data)

    def test_autosave_validates_and_enforces_post_csrf_and_login(self):
        url = reverse("save_creation_draft")
        self.assertEqual(self.client.get(url).status_code, 405)
        for data in [{"user_id": self.other.pk}, {"title": "x" * 101}, {"script": 42}, []]:
            self.assertEqual(self.save_draft(data).status_code, 400)
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.user)
        self.assertEqual(csrf.post(url, '{}', content_type="application/json").status_code, 403)
        self.client.logout(); self.assertEqual(self.save_draft({}).status_code, 302)

    def test_creation_clears_only_consumed_revision_and_rejects_late_autosave(self):
        self.save_draft(DATA)
        response = self.client.post(reverse("lesson_create"), {**DATA, "draft_revision": "1"})
        self.assertEqual(response.status_code, 302)
        draft = CreationDraft.objects.get(); self.assertEqual(draft.data, {})
        self.assertEqual(self.save_draft(DATA, 1).status_code, 409)
        self.assertEqual(VideoJob.objects.count(), 1)
        self.save_draft({"title": "New device idea"}, draft.revision)
        self.client.post(reverse("lesson_create"), {**DATA, "draft_revision": "1"})
        self.assertEqual(CreationDraft.objects.get().data["title"], "New device idea")

    def test_invalid_form_keeps_saved_draft_and_original_revision(self):
        self.save_draft({"title": "Saved"})
        response = self.client.post(reverse("lesson_create"), {**DATA, "subject": "", "draft_revision": "0"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["draft_revision"], 0)
        self.assertEqual(CreationDraft.objects.get().data, {"title": "Saved"})

    def test_first_submission_blocks_a_late_initial_save(self):
        self.assertFalse(CreationDraft.objects.exists())
        response = self.client.post(reverse("lesson_create"), {**DATA, "draft_revision": "0"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(CreationDraft.objects.get().revision, 1)
        self.assertEqual(self.save_draft(DATA, 0).status_code, 409)
