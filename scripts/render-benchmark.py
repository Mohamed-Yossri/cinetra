"""Render a reviewable, narrated motion benchmark without network or AI calls.

Run on the Lightning machine, using its existing Python environment and Kokoro
models. The --approve flag explicitly approves the included storyboard.
"""

import argparse
import json
from pathlib import Path

from cinetra.cli import digest
from cinetra.contracts import StyleContract
from cinetra.education import LessonBeat, LessonPlan, ResearchSource
from cinetra.education_media import render_lesson


def benchmark_plan():
    return LessonPlan(
        schema_version=2, title="Where does rain come from?", subject="The water cycle",
        mode="educational", audience="beginners", density="accessible", length="short",
        theme_name="Water in motion", music_mood="calm", style=StyleContract(),
        sources=(ResearchSource(
            id="source-01", title="USGS Water Science School: Condensation and the Water Cycle",
            url="https://www.usgs.gov/water-science-school/science/condensation-and-water-cycle",
            excerpt="Paraphrased source notes: Condensation changes gaseous water into liquid. "
                    "It helps form clouds, which can produce rain or frozen precipitation. "
                    "Evaporation is the reverse change from liquid water to vapor.",
        ), ResearchSource(
            id="source-02", title="USGS Water Science School: Follow a Drip Through the Water Cycle",
            url="https://www.usgs.gov/water-science-school/science/follow-a-drip-through-water-cycle",
            excerpt="Paraphrased source notes: Water can evaporate, condense, and return as "
                    "precipitation. Water on land may flow toward lakes and oceans or enter "
                    "the ground. These are possible routes, not a single fixed itinerary.",
        )),
        beats=(
            LessonBeat(id="beat-01", heading="A puddle does not just disappear",
                       narration="Where does a puddle go when the rain stops? Some of its water "
                       "evaporates, changing from a liquid into water vapor, an invisible gas. "
                       "The water has changed form, rather than vanished.",
                       visual="diagram", renderer="ffmpeg", layout="sequence",
                       labels=("Liquid water", "Evaporation", "Water vapor"),
                       visual_prompt="Show the change from liquid water to vapor as a labeled sequence.",
                       source_ids=("source-01",)),
            LessonBeat(id="beat-02", heading="Vapor and clouds are different",
                       narration="Water vapor is invisible. When moist air cools enough, vapor can "
                       "condense into tiny liquid droplets. Clouds contain droplets, ice crystals, "
                       "or both. So a visible cloud is not simply a cloud of water vapor.",
                       visual="diagram", renderer="ffmpeg", layout="comparison",
                       labels=("Vapor: invisible gas", "Clouds: droplets or ice"),
                       visual_prompt="Compare invisible gaseous water with visible cloud droplets and ice.",
                       source_ids=("source-01",)),
            LessonBeat(id="beat-03", heading="One route through a much larger cycle",
                       narration="Water can return as rain or snow, then collect at the surface "
                       "or move into the ground. This loop shows one simplified route. Real water "
                       "takes many paths through the atmosphere, land, and oceans.",
                       visual="diagram", renderer="ffmpeg", layout="cycle",
                       labels=("Evaporation", "Condensation", "Precipitation", "Collection"),
                       visual_prompt="A simplified water cycle, clearly labeled rather than presented as every possible route.",
                       source_ids=("source-01", "source-02")),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approve", action="store_true")
    args = parser.parse_args()
    plan = benchmark_plan()
    print(plan.model_dump_json(indent=2))
    if not args.approve:
        print("Review the storyboard above. Run with --approve and a fresh output directory to render.")
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / "storyboard.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        (args.output / "approval.json").write_text(json.dumps({"sha256": digest(plan)}), encoding="utf-8")
        print(render_lesson(plan, args.output))
