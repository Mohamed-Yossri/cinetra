from types import SimpleNamespace
from unittest.mock import patch

from cinetra.education import plan_lesson
from cinetra.tutor import answer_question, scene_markers


def test_tutor_uses_approved_scenes_recent_context_and_short_answer_budget():
    plan = plan_lesson(
        title="The Moon's path", subject="orbits", density="accessible", length="short",
        script=("Gravity pulls the Moon inward while its motion carries it forward. "
                "These two effects curve its path around Earth instead of letting it "
                "travel away in a straight line."), animated=True,
    )
    with patch("cinetra.tutor.NIMClient") as client:
        client.return_value.complete.return_value = "  The Moon keeps moving forward.  "
        answer = answer_question(plan, "Why does the Moon keep moving?",
                                 [SimpleNamespace(question="What is gravity?", answer="An attraction.")])
    prompt = client.return_value.complete.call_args.args[0]
    assert "Scene 1:" in prompt
    assert "What is gravity?" in prompt
    assert "Why does the Moon keep moving?" in prompt
    assert client.return_value.complete.call_args.kwargs["max_tokens"] == 550
    assert answer == "The Moon keeps moving forward."


def test_tutor_keeps_the_end_of_previous_answers_for_followups():
    plan=plan_lesson(title='Orbit',subject='Moon orbit',density='balanced',length='short',animated=True,
        script='Gravity pulls the Moon inward while it moves forward. Together these effects curve its path, forming an orbit rather than a straight line.')
    previous='An explanation. '*100+'The final example compares a curved path to a turning bicycle.'
    with patch('cinetra.tutor.NIMClient') as client:
        client.return_value.complete.return_value='The bicycle analogy means its direction keeps changing.'
        answer_question(plan,'Why a bicycle?',[SimpleNamespace(question='Give an example',answer=previous)])
    prompt=client.return_value.complete.call_args.args[0]
    assert previous in prompt and 'AUDIENCE:' in prompt
    assert client.call_args.kwargs['max_calls']==1


def test_rewatch_markers_use_real_manifest_starts_and_known_scenes_only():
    plan=plan_lesson(title='Orbit',subject='Moon orbit',density='balanced',length='short',animated=True,
        script='Gravity pulls the Moon inward while it moves forward. Together these effects curve its path, forming an orbit rather than a straight line.')
    marker=scene_markers(plan,{'beats':[{'id':plan.beats[0].id,'start':12.75},{'id':'invented','start':90}]})
    assert marker==[{'number':1,'start':12.75,'title':plan.beats[0].heading}]
    for invalid in (-1,float('nan'),float('inf'),'12',True,None):
        assert scene_markers(plan,{'beats':[{'id':plan.beats[0].id,'start':invalid}]})==[]
    assert scene_markers(plan,{'beats':None})==[]
