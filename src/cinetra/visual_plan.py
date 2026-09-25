"""Approved, data-driven visual recipes shared by the lesson renderers.

These are illustrative mechanisms, not a general claim that numeric data was
measured. Renderer selection is explicit and belongs to the approval contract.
"""

from typing import Annotated, Literal
from pydantic import Field, model_validator
from .contracts import Contract

MATH_VISUALS = {"scatter", "feature_space", "bars", "orbit", "wave"}
MOTION_VISUALS = {"network", "process", "comparison", "image", "illustration", "cutout", "kinetic"}


class VisualPlan(Contract):
    kind: Literal["scatter", "feature_space", "bars", "orbit", "wave", "network",
                  "process", "comparison", "image", "illustration", "cutout", "kinetic", "generated"]
    focus: Literal["overview", "separate", "margin", "classify", "transform", "compare", "flow", "reveal"] = "overview"
    labels: tuple[Annotated[str, Field(min_length=1, max_length=40)], ...] = Field(default=(), max_length=6)
    values: tuple[Annotated[float, Field(ge=0, le=1000000, allow_inf_nan=False)], ...] = Field(default=(), max_length=6)
    # Optional explicit illustrative scatter data, in a normalized -1..1 space.
    points: tuple[tuple[Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)],
                        Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)], Literal[0, 1]], ...] = Field(default=(), max_length=40)
    asset_query: str = Field(default="", max_length=100)
    image_prompt: str = Field(default="", max_length=600)
    actions: tuple[Annotated[str, Field(min_length=3, max_length=160)], ...] = Field(min_length=2, max_length=4)
    illustrative: bool = True

    @model_validator(mode="after")
    def coherent(self):
        if any(not label.strip() for label in self.labels):
            raise ValueError("Visual labels cannot be blank")
        if self.kind == "bars" and (len(self.values) < 2 or len(self.labels) != len(self.values)):
            raise ValueError("A chart needs two to six explicit values with matching labels")
        if self.kind in {"image", "cutout"} and not 1 <= len(self.asset_query.split()) <= 8:
            raise ValueError("Image scenes need a short, concrete asset query")
        if self.kind == "illustration" and len(self.image_prompt.strip()) < 10:
            raise ValueError("Generated illustrations need a reviewed description of the image")
        if self.kind in {"scatter", "feature_space", "bars", "orbit", "wave"} and not self.illustrative:
            raise ValueError("Current mathematical recipes are explicitly illustrative")
        return self

    @property
    def engine(self):
        return "manim" if self.kind in MATH_VISUALS or self.kind == "generated" else "revideo"
