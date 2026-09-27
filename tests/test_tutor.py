from types import SimpleNamespace
from unittest.mock import patch

from cinetra.education import plan_lesson
from cinetra.tutor import answer_question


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
