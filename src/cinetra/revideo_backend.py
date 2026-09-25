"""Trusted Revideo motion template; no generated JavaScript is executed."""

import json
import os
from pathlib import Path
from .contracts import SceneSpec, StyleContract
from .media import normalize, validate
from .process import run_logged
from .lesson_revideo import _node_executable, _validate_raw_timing


class RevideoRenderer:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def render(self, scene_spec: SceneSpec, style: StyleContract) -> Path:
        if scene_spec.mode != "template":
            raise ValueError("Revideo currently supports mode=template only")
        project = Path(__file__).resolve().parents[2] / "revideo"
        if not (project / "node_modules").exists():
            raise RuntimeError("Run npm ci in revideo first")
        work = self.root / scene_spec.id
        work.mkdir(parents=True)
        spec = work / "spec.json"
        spec.write_text(
            json.dumps({"scene": scene_spec.model_dump(), "style": style.model_dump()})
        )
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
        node = _node_executable()
        env["PATH"] = str(node.parent) + os.pathsep + env.get("PATH", os.defpath)
        env["DISABLE_TELEMETRY"] = "true"
        run_logged(
            [str(node), "render.mjs", str(spec), str(work)],
            cwd=project,
            env=env,
            log=work / "render.log",
            timeout=180,
        )
        _validate_raw_timing(work / "raw.mp4", style, scene_spec.duration)
        clip = normalize(
            work / "raw.mp4", work / "clip.mp4", style, scene_spec.duration
        )
        errors, _ = validate(clip, style, scene_spec.duration)
        (work / "report.json").write_text(
            json.dumps(
                {"backend": "revideo", "template": True, "errors": errors}, indent=2
            )
        )
        if errors:
            raise RuntimeError("; ".join(errors))
        return clip
