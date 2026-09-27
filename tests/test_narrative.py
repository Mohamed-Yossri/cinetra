import json
from copy import deepcopy
import pytest
from cinetra.cli import digest
from cinetra.education import LessonPlan, plan_lesson, split_script
from cinetra.narrative import NarrativeBrief, NarrativeError, build_narrative

INTRO = "A support vector machine learns a boundary between labeled groups of examples. Its nearest examples influence that boundary. A useful first step is to draw the observations and look for a gap between the groups."
ENDING = "The margin describes the space around a decision boundary. Support vectors sit closest to it and determine its position. That is the central idea: use the nearest examples to choose a separating boundary with room on either side."


def outline(words=(100,)):
    return {"goal":"Explain how a support vector machine separates labeled examples.",
        "scope_note":"A focused explanation is sufficient; extra time would repeat the same point.",
        "sections":[{"title":f"Part {i+1}", "purpose":"Explain a distinct step and connect it to the main question.",
                     "points":["Use labeled examples"], "words":value} for i,value in enumerate(words)]}


class Client:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.prompts = []
    def complete(self, prompt, **kwargs):
        self.prompts.append(prompt)
        value = next(self.responses)
        if isinstance(value, Exception): raise value
        if isinstance(value, str): return value
        return json.dumps(value)


def visual(script):
    return {"beats":[{"heading":"A separating boundary", "visual_plan":{"kind":"scatter", "focus":"margin"}}
                      for _ in split_script(script)]}


def brief(**kwargs):
    return NarrativeBrief(title="SVM", subject="Support vector machines", **kwargs)


@pytest.mark.parametrize("duration_mode,target_seconds", [("auto",None),("aim",270),("budget",60)])
def test_short_topic_does_not_get_padded_to_a_time(duration_mode, target_seconds):
    client = Client(outline(), {"script":INTRO,"summary":"Labeled examples and the separating gap are established."},
                    {"replacements":[]}, visual(INTRO))
    state = {}
    plan = build_narrative(brief(duration_mode=duration_mode,target_seconds=target_seconds), (), client, state, lambda *a:None)
    assert " ".join(b.narration for b in plan.beats) == INTRO
    assert plan.schema_version == 4 and plan.duration_mode == duration_mode
    assert len(client.prompts) == 4
    assert "NO minimum" in client.prompts[0]


def test_resume_reuses_completed_sections_with_global_and_recent_context():
    state, snapshots = {}, []
    first = Client(outline((180,180)), {"script":INTRO,"summary":"Labeled examples and the boundary have been introduced."}, RuntimeError("outage"))
    with pytest.raises(RuntimeError):
        build_narrative(brief(), (), first, state, lambda current,label:snapshots.append(deepcopy(current)))
    assert state["section_0"]["script"] == INTRO and "section_1" not in state
    assert snapshots[-1]["script"] == INTRO
    second = Client({"script":ENDING,"summary":"The nearest examples determine the margin and boundary."},
                    {"replacements":[]}, visual(INTRO+" "+ENDING))
    plan = build_narrative(brief(), (), second, state, lambda *a:None)
    assert len(second.prompts) == 3
    assert "already_covered" in second.prompts[0] and "previous_ending" in second.prompts[0]
    assert INTRO in second.prompts[0] and "outline" in second.prompts[0]
    assert " ".join(b.narration for b in plan.beats) == INTRO+" "+ENDING
    assert "replacements" in second.prompts[1]
    assert all(b.visual_plan is not None for b in plan.beats)


def test_authored_script_preserved_and_visuals_batched():
    script = " ".join(f"Observation {i} shows a different arrangement of labeled points in this illustrative classification example." for i in range(45))
    chunks = split_script(script)
    answers = [visual(" ".join(chunks[i:i+12])) for i in range(0,len(chunks),12)]
    client = Client(*answers)
    state = {}
    plan = build_narrative(brief(script=script,duration_mode="budget",target_seconds=60), (), client, state, lambda *a:None)
    assert " ".join(b.narration for b in plan.beats) == script
    assert len(client.prompts) == len(answers) > 1
    assert "outline" not in state


def test_unfinished_section_is_not_cached_as_success():
    state = {}
    incomplete={"script":INTRO[:-1],"summary":"A boundary was introduced, but the ending is cut"}
    client = Client(outline(), incomplete, incomplete)
    with pytest.raises(NarrativeError, match="unfinished"):
        build_narrative(brief(), (), client, state, lambda *a:None)
    assert "outline" in state and "section_0" not in state


def test_short_outline_drafts_every_section_in_one_call():
    parts=[{"script":INTRO,"summary":"The labeled examples and a separating boundary are established."},
           {"script":ENDING,"summary":"The margin and support vectors connect back to the main idea."}]
    client=Client(outline((100,100)), {"parts":parts}, {"replacements":[]}, visual(INTRO+' '+ENDING))
    state={}
    plan=build_narrative(brief(), (), client, state, lambda *a:None)
    assert len(client.prompts)==4 and 'Exactly 2 parts' in client.prompts[1]
    assert ' '.join(b.narration for b in plan.beats)==INTRO+' '+ENDING


def test_short_draft_cannot_silently_skip_an_outline_section():
    incomplete={"parts":[{"script":INTRO,"summary":"Only the first section was written."}]}
    client=Client(outline((100,100)), incomplete, incomplete)
    state={}
    with pytest.raises(NarrativeError,match="skipped"):
        build_narrative(brief(), (), client, state, lambda *a:None)
    assert 'section_0' not in state and 'outline' in state


def test_combined_short_draft_uses_the_brief_budget_instead_of_one_section_cap():
    parts=[{'script':' '.join(f'Example {section}-{i} shows a different arrangement of labeled points beside a separating boundary.'
                            for i in range(11)), 'summary':f'Section {section} establishes a different classification example.'}
           for section in range(3)]
    script=' '.join(part['script'] for part in parts)
    assert 400 < len(script.split()) < 650
    chunks=split_script(script)
    client=Client(outline((90,90,90)),{'parts':parts},{'replacements':[{'index':0,'script':script}]},
                  *[visual(' '.join(chunks[i:i+12])) for i in range(0,len(chunks),12)])
    plan=build_narrative(brief(duration_mode='aim',target_seconds=270), (), client, {}, lambda *a:None)
    assert ' '.join(b.narration for b in plan.beats)==script


def test_draft_repair_reuses_candidate_after_interrupted_request():
    incomplete={"script":INTRO[:-1],"summary":"The explanation ended without a complete sentence."}
    state={}
    with pytest.raises(RuntimeError):
        build_narrative(brief(), (), Client(outline(),incomplete,RuntimeError()), state, lambda *a:None)
    assert state['draft_candidate_0']==incomplete
    client=Client({'script':INTRO,'summary':'Labeled examples and a separating boundary are now established.'},
                  {'replacements':[]},visual(INTRO))
    plan=build_narrative(brief(), (), client, state, lambda *a:None)
    assert 'Repair this draft' in client.prompts[0] and len(client.prompts)==3
    assert ' '.join(b.narration for b in plan.beats)==INTRO


def test_internal_reference_markers_are_repaired_before_spoken_text_is_saved():
    sources=[{'id':'source-01','title':'Classification reference','url':'https://example.org/source',
              'excerpt':'Support vectors are training examples that define the separating margin.'}]
    contaminated={'script':INTRO+' This agrees with source-01.', 'summary':'The source and separating boundary are established.'}
    corrected={'script':INTRO,'summary':'The separating boundary and labeled examples are established.'}
    client=Client(outline(),contaminated,corrected,{'replacements':[]},visual(INTRO))
    plan=build_narrative(brief(),sources,client,{},lambda *a:None)
    assert 'source-01' not in client.prompts[0] and 'source-01' not in client.prompts[1]
    assert 'source-01' in client.prompts[-1]
    assert ' '.join(b.narration for b in plan.beats)==INTRO


def test_derived_outline_metadata_is_ignored_without_spending_a_repair_call():
    proposed = {**outline(), "total_words":100}
    proposed["sections"][0]["points"] = [f"Explain point {i}" for i in range(6)]
    client=Client(proposed, {"script":INTRO,"summary":"The boundary and labeled examples have been established."},
                  {"replacements":[]}, visual(INTRO))
    state={}
    build_narrative(brief(), (), client, state, lambda *a:None)
    assert len(client.prompts)==4 and "total_words" not in state["outline"]


def test_resume_refuses_changed_brief():
    state = {}
    with pytest.raises(RuntimeError):
        build_narrative(brief(), (), Client(outline(), RuntimeError()), state, lambda *a:None)
    with pytest.raises(NarrativeError, match="changed"):
        build_narrative(brief(audience="advanced"), (), Client(), state, lambda *a:None)


def test_json_repair_resumes_saved_response_without_redrafting_completed_work():
    state = {}
    malformed = '{"replacements":[], "note":"Fixed "quotes" in review."}'
    first = Client(outline(), {"script":INTRO,"summary":"Labeled examples and the boundary are established."},
                   malformed, RuntimeError("interrupted during format repair"))
    with pytest.raises(RuntimeError):
        build_narrative(brief(), (), first, state, lambda *a:None)
    assert state["pending_json"]["response"] == malformed
    assert state["section_0"]["script"] == INTRO
    second = Client({"replacements":[]}, visual(INTRO))
    plan = build_narrative(brief(), (), second, state, lambda *a:None)
    assert len(second.prompts) == 2 and "Repair JSON syntax only" in second.prompts[0]
    assert "pending_json" not in state
    assert " ".join(b.narration for b in plan.beats) == INTRO


def test_format_repair_is_bounded_when_both_responses_are_malformed():
    client = Client("not JSON", "still not JSON")
    state = {}
    with pytest.raises(NarrativeError, match="format"):
        build_narrative(brief(), (), client, state, lambda *a:None)
    assert len(client.prompts) == 2 and "outline" not in state


def test_over_budget_outline_is_repaired_without_forcing_extra_narration():
    client = Client(outline((200,200)), outline((80,)),
                    {"script":INTRO,"summary":"Labeled examples and their separating boundary are established."},
                    {"replacements":[]}, visual(INTRO))
    state = {}
    build_narrative(brief(duration_mode="budget",target_seconds=60), (), client, state, lambda *a:None)
    assert state["outline_issues"] == ["word_budget"]
    assert state["script"] == INTRO


def test_new_duration_fields_do_not_change_legacy_approval_hashes():
    old = plan_lesson(title="SVM",subject="Support vector machines",script=INTRO,length="short",density="balanced",animated=True)
    assert old.approval_json() == old.model_dump_json(exclude={"duration_mode","target_seconds"})
    updated = old.model_dump(mode="json")
    updated.update(schema_version=4,duration_mode="auto")
    automatic = LessonPlan.model_validate(updated)
    updated.update(duration_mode="aim",target_seconds=60)
    aimed = LessonPlan.model_validate(updated)
    assert digest(automatic) != digest(aimed)
    updated["schema_version"] = 3
    with pytest.raises(ValueError, match="version 4"):
        LessonPlan.model_validate(updated)


def test_global_illustration_budget_survives_batch_boundaries():
    script = " ".join(f"Archive collection {i} preserves records of a different family and provides context about their everyday lives." for i in range(35))
    chunks = split_script(script)
    class Images:
        calls = 0
        def complete(self,prompt,**kwargs):
            self.calls += 1
            if "Repair only" in prompt:
                import re
                indices = [int(n) for n in re.findall(r"(?m)^(\d+)\. ", prompt)]
                return json.dumps({"beats":[{"index":i,"visual_plan":{"kind":"image","asset_query":"archive letters"}} for i in indices]})
            batch = json.loads(prompt.split('CHUNKS:\n')[1])
            return json.dumps({"beats":[{"visual_plan":{"kind":"illustration","image_prompt":"An old handwritten letter resting on a wooden table"}} for _ in batch]})
    plan = build_narrative(brief(script=script), (), Images(), {}, lambda *a:None)
    assert sum(b.visual_plan.kind == "illustration" for b in plan.beats) <= 2
