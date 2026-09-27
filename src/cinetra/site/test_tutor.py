import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from cinetra.education import plan_lesson
from .lifecycle import tutor_request_lock
from .models import VideoJob, TutorTurn, TutorReservation


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    STORAGES={"staticfiles":{"BACKEND":"django.contrib.staticfiles.storage.StaticFilesStorage"}})
class TutorChatTests(TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        override = override_settings(DATA_DIR=Path(temporary.name))
        override.enable(); self.addCleanup(override.disable)
        self.user = User.objects.create_user("learner@example.invalid", password="test password")
        self.client.force_login(self.user)
        plan = plan_lesson(title="Orbits",subject="Moon orbit",density="balanced",length="short",animated=True,
            script="Gravity pulls the Moon inward while its motion carries it forward. Together, these effects curve its path around Earth, rather than sending it away along a straight line.")
        self.job = VideoJob.objects.create(user=self.user,title=plan.title,status="complete",storyboard=plan.model_dump(mode="json"))
        self.url = reverse("ask_tutor",args=[self.job.pk])
        self.data = {"question":"Why doesn't it fall straight down?","request_id":str(uuid.uuid4())}

    def send(self, **changes):
        return self.client.post(self.url,{**self.data,**changes},HTTP_ACCEPT="application/json")

    def test_json_reply_is_saved_and_duplicate_delivery_does_not_spend_another_call(self):
        with patch("cinetra.site.views.answer_question",return_value="Its forward motion matters.") as answer:
            first=self.send(); second=self.send()
        self.assertEqual(first.status_code,200)
        self.assertEqual(first.json(),second.json())
        self.assertEqual(first.json()['question'],self.data['question'])
        self.assertEqual(first['Cache-Control'],'private, no-store')
        self.assertEqual(answer.call_count,1)
        self.assertEqual(TutorTurn.objects.count(),1)
        self.assertEqual(TutorReservation.objects.count(),1)
        page=self.client.get(reverse('job',args=[self.job.pk]))
        self.assertContains(page,'role="log"')
        self.assertContains(page,'Its forward motion matters.')

    def test_same_request_id_cannot_be_reused_for_a_different_question(self):
        with patch("cinetra.site.views.answer_question",return_value="An answer."):
            self.send()
        self.assertEqual(self.send(question="A different question?").status_code,409)
        self.assertEqual(TutorReservation.objects.count(),1)

    def test_failure_is_inline_and_can_retry_the_same_message(self):
        with patch("cinetra.site.views.answer_question",side_effect=RuntimeError('private provider response')):
            response=self.send()
        self.assertEqual(response.status_code,503)
        self.assertNotIn('private provider response',response.content.decode())
        self.assertEqual(TutorTurn.objects.count(),0)
        with patch("cinetra.site.views.answer_question",return_value="Try thinking of a curved path."):
            self.assertEqual(self.send().status_code,200)
        self.assertEqual(TutorReservation.objects.count(),2)

    @override_settings(WEB_TUTOR_DAILY_LIMIT=0)
    def test_quota_failure_is_json_and_does_not_call_provider(self):
        with patch("cinetra.site.views.answer_question") as answer:
            self.assertEqual(self.send().status_code,429)
            answer.assert_not_called()
        self.assertEqual(TutorReservation.objects.count(),0)

    def test_replayed_saved_answer_is_available_even_after_daily_allowance_is_used(self):
        with patch("cinetra.site.views.answer_question",return_value="Saved answer."):
            self.send()
        with override_settings(WEB_TUTOR_DAILY_LIMIT=0):
            self.assertEqual(self.send().json()['answer'],'Saved answer.')
        self.assertEqual(TutorReservation.objects.count(),1)

    def test_duplicate_inflight_request_cannot_start_a_second_provider_call(self):
        with tutor_request_lock(self.job.pk), patch("cinetra.site.views.answer_question") as answer:
            self.assertEqual(self.send().status_code,409)
            answer.assert_not_called()
        self.assertEqual(TutorReservation.objects.count(),0)

    def test_json_endpoint_keeps_ownership_completion_and_csrf_checks(self):
        self.client.force_login(User.objects.create_user('other@example.invalid'))
        self.assertEqual(self.send().status_code,404)
        self.client.force_login(self.user)
        self.job.status='draft';self.job.save()
        self.assertEqual(self.send().status_code,409)
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.user)
        self.assertEqual(csrf.post(self.url,self.data,HTTP_ACCEPT='application/json').status_code,403)
        self.assertEqual(TutorReservation.objects.count(),0)

    def test_invalid_question_or_message_identity_does_not_spend_credit(self):
        self.assertEqual(self.send(question='  ').status_code,400)
        self.assertEqual(self.send(request_id='bad-id').status_code,400)
        self.assertEqual(TutorReservation.objects.count(),0)

    def test_four_recent_turns_are_sent_in_conversation_order(self):
        for index in range(6):
            TutorTurn.objects.create(job=self.job,question=f'Question {index}',answer=f'Answer {index}')
        with patch('cinetra.site.views.answer_question',return_value='A follow-up.') as answer:
            self.send()
        self.assertEqual([turn.question for turn in answer.call_args.args[2]], [f'Question {i}' for i in range(2,6)])
