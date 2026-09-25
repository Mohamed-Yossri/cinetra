from pathlib import Path
from typing import Literal, Protocol
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StyleContract(Contract):
    width: int = Field(default=1280, ge=320, le=3840, multiple_of=2)
    height: int = Field(default=720, ge=240, le=2160, multiple_of=2)
    fps: int = Field(default=30, ge=12, le=60)
    background: str = Field(default="#101827", pattern=r"^#[0-9a-fA-F]{6}$")
    foreground: str = Field(default="#F3F7FF", pattern=r"^#[0-9a-fA-F]{6}$")
    accent: str = Field(default="#55DDCC", pattern=r"^#[0-9a-fA-F]{6}$")
    font: str = Field(default="DejaVu Sans", min_length=1, max_length=80)
    audio_lufs: float = Field(default=-16, ge=-24, le=-12)
    audio_sample_rate: Literal[48000] = 48000


class SceneSpec(Contract):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    prompt: str = Field(min_length=1, max_length=8000)
    title: str = Field(min_length=1, max_length=100)
    duration: float = Field(default=6, ge=2, le=60)
    backend: Literal["manim", "revideo"] = "manim"
    mode: Literal["generated", "template"] = "generated"
    estimated_cost_usd: Literal[0] = 0

    @model_validator(mode="after")
    def supported_mode(self):
        if self.backend == "revideo" and self.mode != "template":
            raise ValueError("Revideo supports template mode only in Phase 1")
        return self


class Storyboard(Contract):
    style: StyleContract = Field(default_factory=StyleContract)
    scenes: tuple[SceneSpec, ...] = Field(min_length=1, max_length=30)
    cost_ceiling_usd: Literal[0] = 0

    @model_validator(mode="after")
    def unique_ids(self):
        if len({s.id for s in self.scenes}) != len(self.scenes):
            raise ValueError("Scene ids must be unique")
        return self


class Renderer(Protocol):
    def render(self, scene_spec: SceneSpec, style: StyleContract) -> Path: ...
