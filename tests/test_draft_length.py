import json
import pytest
from cinetra.education import LENGTHS, ScriptDraftError, estimated_seconds, plan_lesson


def narration(words):
    return " ".join(["A support vector machine learns a decision boundary from labeled examples."] * (words // 12 + 1)).split()[:words - 1] + ["Finally."]


@pytest.mark.parametrize("length", ["short", "standard", "deep"])
def test_ai_draft_repairs_length_before_designing_visuals(length):
    low, high = LENGTHS[length]
    text = " ".join(narration((low + high) // 2))
    class Planner:
        calls = 0
        def complete(self, prompt, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return json.dumps({"script": "Too little narration to fill the requested video."})
            if self.calls == 2:
                assert f"{low}-{high}" in prompt
                return json.dumps({"script": text})
            return "{}"
    planner = Planner()
    plan = plan_lesson(title="SVM", subject="support vector machines", script="", length=length,
                       density="balanced", animated=True, client=planner)
    assert planner.calls == 3
    assert " ".join(b.narration for b in plan.beats) == text
    if length == "deep":
        assert 240 <= estimated_seconds(len(text.split())) <= 300


def test_short_deep_draft_is_not_accepted_and_original_words_are_retained():
    text = " ".join(narration(342))
    class Planner:
        calls = 0
        def complete(self, prompt, **kwargs):
            self.calls += 1
            return json.dumps({"script": text})
    planner = Planner()
    with pytest.raises(ScriptDraftError) as failure:
        plan_lesson(title="SVM", subject="support vector machines", script="", length="deep",
                    density="balanced", animated=True, client=planner)
    assert failure.value.script == text
    assert planner.calls == 2


def test_authored_script_is_never_expanded_to_meet_target():
    text = " ".join(narration(45))
    plan = plan_lesson(title="SVM", subject="support vector machines", script=text, length="deep",
                       density="balanced", animated=True)
    assert " ".join(b.narration for b in plan.beats) == text
