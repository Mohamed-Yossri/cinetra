"""A reviewed mixed-renderer SVM explanation. Run only on the Lightning host.

Prints its exact storyboard first. --approve renders with installed local image
and voice models, trusted Manim and Revideo; it makes no NIM requests.
"""

import argparse
import json
from pathlib import Path

from cinetra.cli import digest
from cinetra.contracts import StyleContract
from cinetra.education import LessonBeat, LessonPlan, ResearchSource
from cinetra.education_media import render_lesson
from cinetra.visual_director import recipe_actions
from cinetra.visual_plan import VisualPlan


def benchmark_plan():
    scenes = [
        ("Can a line sort these?", "illustration", "reveal", ("Apples", "Oranges"),
         "Imagine teaching a computer to distinguish apples from oranges using measurements. "
         "A support vector machine can learn a decision boundary from labeled examples. "
         "These pictures are an illustration, not a training dataset.",
         "A clean editorial still life of three recognizable whole apples on the left and three whole oranges on the right, "
         "separated by open space on a dark navy tabletop. Simple silhouettes, subtle studio lighting, no text, no letters, no chart."),
        ("Turn examples into points", "scatter", "overview", ("Class A", "Class B"),
         "Now each dot represents an example described by two numerical features. "
         "The colors mark its known class. We will use a deliberately simple, separable example "
         "to see what the decision boundary does.", ""),
        ("Give the boundary breathing room", "scatter", "margin", ("Class A", "Class B"),
         "Several lines can separate these groups. For this separable case, the support vector machine "
         "seeks the widest margin. The closest examples constrain that gap; they are support vectors. "
         "Real overlapping data requires a tradeoff between margin and errors.", ""),
        ("Classify a new example", "scatter", "classify", ("Class A", "Class B"),
         "Once the boundary is learned, a new example lands on one side or the other. "
         "That side determines its predicted class. A prediction can still be wrong; "
         "test examples help measure how well the rule generalizes.", ""),
        ("When a straight line cannot separate", "feature_space", "transform", ("Inner group", "Outer group"),
         "What if one group surrounds the other? Here we add a radial feature: x squared plus y squared. "
         "The lifted groups can be separated by a plane. This illustrates feature mapping. "
         "A kernel computes similarities in a feature space without necessarily constructing those coordinates.", ""),
        ("The same rule meets new data", "process", "flow", ("Measurements", "Learned rule", "Prediction"),
         "The workflow is now concrete: measure the input, apply the learned decision rule, and return a prediction. "
         "The moving object illustrates those stages. The real model operates on numbers, not on the picture itself.", ""),
    ]
    beats = []
    for index, (heading, kind, focus, labels, narration, image_prompt) in enumerate(scenes, 1):
        visual = VisualPlan(kind=kind, focus=focus, labels=labels,
                            actions=recipe_actions(kind, focus), image_prompt=image_prompt)
        beats.append(LessonBeat(id=f"beat-{index:02d}", heading=heading, narration=narration,
            visual="diagram", renderer=visual.engine, visual_plan=visual,
            visual_prompt=". ".join(visual.actions), source_ids=("source-01",)))
    return LessonPlan(schema_version=3, title="How a support vector machine finds a boundary",
        subject="Support vector classification: margin, prediction and feature mapping",
        mode="educational", audience="beginners", density="balanced", length="short",
        style=StyleContract(), theme_name="Objects, boundaries and transformations", music_mood="calm",
        sources=(ResearchSource(id="source-01", title="scikit-learn: Support Vector Machines",
            url="https://scikit-learn.org/stable/modules/svm.html",
            excerpt="Paraphrased reference notes: SVMs support supervised classification. Their decision "
            "function depends on support vectors. Linear classification balances margin and errors; "
            "kernels compute inner products in an implicit feature space. The fruit pictures and "
            "radial lift in this video are illustrative examples, not measured data or all possible kernels."),),
        beats=tuple(beats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approve", action="store_true")
    args = parser.parse_args()
    plan = benchmark_plan()
    if not args.approve:
        print(plan.model_dump_json(indent=2))
        print("Review this storyboard, then run with --approve and a fresh output directory.")
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "storyboard.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        (args.output / "approval.json").write_text(json.dumps({"sha256": digest(plan)}), encoding="utf-8")
        print(render_lesson(plan, args.output, on_progress=lambda i, total, message: print(message, flush=True)))
