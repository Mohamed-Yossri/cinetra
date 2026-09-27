import tempfile
from pathlib import Path
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.urls import reverse
from cinetra.education import LessonPlan, plan_lesson
from cinetra.cli import digest
from cinetra.narrative import MAX_PLANNING_CALLS, NarrativeError
from .models import VideoJob, PlanningReservation, PlanningCall, RenderReservation
from .planning import reserve_call, execute_planning

DATA = {"title":"SVM", "subject":"Support vector machines", "script":"", "mode":"educational",
        "audience":"general", "density":"balanced", "voice":"af_heart", "duration_mode":"auto"}
TEXT = "A support vector machine learns a decision boundary from labeled examples. The nearest examples determine a margin around that boundary, and new examples are classified according to which side they occupy."


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    STORAGES={"staticfiles":{"BACKEND":"django.contrib.staticfiles.storage.StaticFilesStorage"}})
class PlanningTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        settings = override_settings(DATA_DIR=Path(self.tmp.name))
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user("writer@example.invalid",password="test password")
        self.other = User.objects.create_user("other@example.invalid",password="test password")
        self.client.force_login(self.user)

    def enqueue(self):
        with patch('cinetra.site.views.NIMClient') as provider, patch('cinetra.site.views.lookup_sources') as lookup:
            response = self.client.post(reverse('lesson_create'), DATA)
            provider.assert_not_called()
            lookup.assert_not_called()
        self.assertEqual(response.status_code,302)
        return VideoJob.objects.get()

    def test_new_form_defaults_to_automatic_and_creation_is_background_only(self):
        response = self.client.get(reverse('lesson_create'))
        self.assertContains(response,'value="auto" selected')
        job = self.enqueue()
        self.assertEqual(job.status,'planning_queued')
        self.assertIsNone(job.planning_request['target_seconds'])
        self.assertEqual(PlanningReservation.objects.count(),1)
        self.assertEqual(RenderReservation.objects.count(),0)
        self.assertContains(self.client.get(reverse('job',args=[job.pk])), 'Writing your video')
        self.assertEqual(self.client.post(reverse('approve',args=[job.pk])).status_code,409)

    def test_timing_input_validation_and_ownership(self):
        response=self.client.post(reverse('lesson_create'),{**DATA,'duration_mode':'aim','target_seconds':1200})
        self.assertEqual(response.status_code,200)
        self.assertFalse(VideoJob.objects.exists())
        job=self.enqueue()
        self.client.force_login(self.other)
        for name in ('job','status','asset_preview'):
            args=[job.pk,'beat-01'] if name=='asset_preview' else [job.pk]
            self.assertEqual(self.client.get(reverse(name,args=args)).status_code,404)
        self.assertEqual(self.client.post(reverse('resume_planning',args=[job.pk])).status_code,404)

    def test_cancel_and_resume_cannot_bypass_planning_or_render_allowances(self):
        job=self.enqueue()
        self.client.post(reverse('cancel',args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status,'planning_stopped')
        self.client.post(reverse('resume_planning',args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status,'planning_queued')
        self.assertEqual(PlanningReservation.objects.count(),1)
        self.assertEqual(RenderReservation.objects.count(),0)

    def test_request_budget_is_persistent_and_survives_deletion(self):
        job=self.enqueue()
        job.status='planning';job.save()
        for _ in range(MAX_PLANNING_CALLS):reserve_call(job.pk)
        with self.assertRaises(NarrativeError):reserve_call(job.pk)
        job.delete()
        self.assertEqual(PlanningCall.objects.count(),MAX_PLANNING_CALLS)

    @override_settings(WEB_PLANNING_REQUEST_LIMIT=1)
    def test_shared_request_budget_blocks_before_provider_call(self):
        job=self.enqueue();job.status='planning';job.save()
        reserve_call(job.pk)
        with self.assertRaises(NarrativeError):reserve_call(job.pk)
        self.assertEqual(PlanningCall.objects.count(),1)
        job.status='planning_failed';job.save()
        self.client.post(reverse('resume_planning',args=[job.pk]))
        job.refresh_from_db()
        self.assertEqual(job.status,'planning_failed')

    def test_version_four_review_edit_and_approval_keep_duration_and_freeze_visuals(self):
        job=self.enqueue()
        plan=plan_lesson(title='SVM',subject='Support vector machines',script=TEXT,density='balanced',length='short',animated=True)
        raw=plan.model_dump(mode='json')
        raw.update(schema_version=4,duration_mode='aim',target_seconds=270)
        job.storyboard=raw;job.status='draft';job.save()
        old_hash=digest(LessonPlan.model_validate(raw))
        beat=raw['beats'][0]
        edit={'heading':'A wider margin','narration':beat['narration'],
              'recipe':'scatter','focus':'margin','visual_labels':'Class A\nClass B','values':'','search_term':''}
        self.client.post(reverse('edit_beat',args=[job.pk,0]),edit)
        job.refresh_from_db()
        reviewed=LessonPlan.model_validate(job.storyboard)
        self.assertNotEqual(digest(reviewed),old_hash)
        self.assertEqual(reviewed.target_seconds,270)
        self.assertContains(self.client.get(reverse('job',args=[job.pk])),'Approximate time target')
        self.assertContains(self.client.get(reverse('job',args=[job.pk])),'shorter than your target')
        self.client.post(reverse('approve',args=[job.pk]),{'review_hash':old_hash})
        job.refresh_from_db();self.assertEqual(job.status,'draft')
        with patch('cinetra.site.views.stage_assets',return_value={}):
            self.client.post(reverse('approve',args=[job.pk]),{'review_hash':digest(reviewed)})
        job.refresh_from_db()
        self.assertEqual(job.status,'queued')
        self.assertEqual(job.approval_hash,digest(reviewed))
        self.assertEqual(self.client.post(reverse('edit_beat',args=[job.pk,0]),edit).status_code,409)
        self.assertEqual(RenderReservation.objects.count(),1)

    def test_worker_publishes_only_unapproved_draft_and_recovers_interrupted_planning(self):
        job=self.enqueue()
        job.status='planning';job.planning_state={'script':TEXT};job.save()
        plan=plan_lesson(title='SVM',subject='Support vector machines',script=TEXT,density='balanced',length='short',animated=True)
        sources=[{"id":"source-01","title":"Reference","url":"https://example.org/source",
                  "excerpt":"A reference excerpt returned as a dictionary by the lookup API."}]
        with patch('cinetra.site.planning.lookup_sources',return_value=sources), patch('cinetra.site.planning.NIMClient'), patch('cinetra.site.planning.build_narrative',return_value=plan) as build:
            call_command('planning_worker',once=True,verbosity=0)
        job.refresh_from_db()
        self.assertEqual(job.status,'draft')
        self.assertEqual(build.call_args.args[3]['script'],TEXT)
        self.assertEqual(build.call_args.args[1],sources)
        self.assertFalse(job.approval_hash)
        self.assertIsNone(job.approved_at)
        self.assertEqual(RenderReservation.objects.count(),0)

    def test_failed_step_retains_saved_script_and_retry_does_not_reset_calls(self):
        job=self.enqueue();job.status='planning';job.planning_state={'script':TEXT};job.save()
        reserve_call(job.pk)
        with patch('cinetra.site.planning.lookup_sources',return_value=()), patch('cinetra.site.planning.NIMClient'), patch('cinetra.site.planning.build_narrative',side_effect=RuntimeError('private provider content')):
            execute_planning(job)
        job.refresh_from_db()
        self.assertEqual(job.status,'planning_failed')
        self.assertEqual(job.planning_state['script'],TEXT)
        self.assertNotIn('private provider content',job.error)
        self.assertContains(self.client.get(reverse('job',args=[job.pk])),TEXT)
        self.client.post(reverse('resume_planning',args=[job.pk]))
        self.assertEqual(PlanningCall.objects.filter(job_id=job.pk).count(),1)

    @override_settings(WEB_PLANNING_DAILY_LIMIT=0)
    def test_queue_quota_precedes_job_creation(self):
        self.assertContains(self.client.post(reverse('lesson_create'),DATA),'allowance is used')
        self.assertFalse(VideoJob.objects.exists())
