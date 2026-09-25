import ast
import json
import os
import re
import sys
from pathlib import Path
from .contracts import SceneSpec, StyleContract
from .media import normalize, validate, probe, copy_sandbox_file
from .process import run_logged

PROMPT = """Return only Python code for Manim Community 0.19.0. Define class GeneratedScene(Scene).
Use only `from manim import *` and optionally math/numpy. No files, network, subprocess, external assets, LaTeX, Tex or MathTex.
Return plain Python source only: no Markdown fence, introduction, or explanation. For dashed paths use DashedVMobject, never set_style(dash_length=...).
Use Text and geometric primitives. Keep all objects inside a 0.4-unit safe margin.
Use the supplied colors and font on EVERY object. Fit text to the frame. No camera/config changes.
End with visible content. Total animation time must equal requested duration. Tell the visual story, not just a title card.

Geometry must remain correct at EVERY animation frame. Define immutable anchors and
derive each moving coordinate directly from normalized time alpha (0 to 1).
Move point-like objects with move_to(position), and update each connected Line with
put_start_and_end_on(anchor, position) using that SAME computed position. Do not
rotate a group cumulatively, recover a VGroup angle, or reuse a stale endpoint.
VGroup has no get_angle() API. Do not move_to(anchor) on a completed mechanism: it
centers the whole bounding box there and moves the anchor. For an arc around a
known center use Arc(..., arc_center=center); moving an Arc's bounding box to the
center does not center the underlying circle there.

Use frame half-width config.frame_width/2 and half-height config.frame_height/2.
Compute the FULL swept extents first, including body radii, stroke and arrow tips;
all x coordinates must remain within +/- (half-width - 0.4), all y coordinates
within +/- (half-height - 0.4). Bound lengths and motion amplitudes to those extents.
If needed, uniformly shrink and center the mechanism rather than independently
clamping connected parts. Fill the usable frame with a legible mechanism.

Prefer one continuous UpdateFromAlphaFunc over the actual visible group. An updater
on an animated ValueTracker is suspended during its own animation; an unrelated
updater can leave visible objects in the renderer's cached static background.
Define update_geometry(alpha), add your actual objects to the scene, and use this
tested scaffold INSIDE construct. scene_duration is the requested number of seconds.
TIMELINE SCAFFOLD:
content = VGroup(*self.mobjects)
self.remove(*self.mobjects)
self.add(content)
update_geometry(0)
self.play(UpdateFromAlphaFunc(content, lambda group, alpha: update_geometry(alpha)), run_time=scene_duration, rate_func=linear)
update_geometry(1)
END SCAFFOLD.
Every update must set positions from the immutable model, not from previous frame
positions. Keep meaningful changes running through the full timeline, not a brief
entrance followed by a static wait. Use only actual Manim Community 0.19 APIs.
"""


def clean_code(text):
    match = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    code = match.group(1) if match else text.strip()
    if not match and not code.startswith(("from manim", "import ")):
        start = code.find("from manim import")
        if start >= 0:
            code = code[start:]
    tree = ast.parse(code)
    if not any(
        isinstance(n, ast.ClassDef) and n.name == "GeneratedScene" for n in tree.body
    ):
        raise ValueError("Missing GeneratedScene")
    return code


def fallback(scene, style):
    return f"""from manim import *
class GeneratedScene(Scene):
    def construct(self):
        title = Text({scene.title!r}, font={style.font!r}, color={style.foreground!r}, font_size=44)
        title.scale_to_fit_width(min(title.width, config.frame_width-1.2))
        title.move_to(UP*0.7)
        line = Line(LEFT*2.6, RIGHT*2.6, color={style.accent!r}).shift(DOWN*0.2)
        label = Text("CINETRA / DETERMINISTIC RENDER", font={style.font!r}, font_size=18, color={style.accent!r}).shift(DOWN*1.1)
        label.scale_to_fit_width(min(label.width, config.frame_width-1.2))
        self.play(FadeIn(title), Create(line), run_time=0.7)
        self.play(FadeIn(label), run_time=0.3)
        self.wait({scene.duration}-1)
"""


def sandbox_render(work, style):
    # Mount only runtime libraries and this attempt's working directory. No home, secrets or network.
    work = Path(work).resolve()
    generated = work / "sandbox"
    generated.mkdir()
    (generated / "scene.py").write_text((work / "scene.py").read_text(), encoding="utf-8")
    venv = Path(sys.prefix).resolve()
    base = Path(sys.base_prefix).resolve()
    command = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
    ]
    for path in [
        "/usr",
        "/lib",
        "/lib64",
        str(base),
        str(venv),
        "/etc/fonts",
        "/etc/ld.so.cache",
    ]:
        if Path(path).exists():
            command.extend(["--ro-bind", path, path])
    interpreter = Path(sys.prefix) / "bin/python"
    if interpreter.is_symlink():
        target = Path(os.readlink(interpreter))
        if target.is_absolute():
            command.extend(["--ro-bind", str(base), str(target.parent.parent)])
    command.extend(
        [
            "--dev",
            "/dev",
            "--tmpfs",
            "/tmp",
            "--bind",
            str(generated),
            "/work",
            "--chdir",
            "/work",
            "--setenv",
            "HOME",
            "/tmp",
            "--setenv",
            "PATH",
            f"{venv}/bin:/usr/bin:/bin",
            "--setenv",
            "LANG",
            "C.UTF-8",
            "--setenv",
            "OPENBLAS_NUM_THREADS",
            "1",
            str(venv / "bin/python"),
            "/work/runner.py",
        ]
    )
    runner = f"""import resource
resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
resource.setrlimit(resource.RLIMIT_FSIZE, (512*1024*1024, 512*1024*1024))
resource.setrlimit(resource.RLIMIT_AS, (4*1024**3, 4*1024**3))
from manim import *
import json
config.pixel_width={style.width}
config.pixel_height={style.height}
config.frame_rate={style.fps}
config.frame_height=8
config.frame_width={8 * style.width / style.height}
config.background_color={style.background!r}
config.media_dir='/work/media'
config.output_file='clip'
config.disable_caching=True
config.verbosity='ERROR'
Text.set_default(font={style.font!r}, color={style.foreground!r})
VMobject.set_default(color={style.accent!r})
from scene import GeneratedScene
violations=[]
original=Scene.update_to_time
def check_bounds(self, t):
    for m in self.mobjects:
        if m.has_points() or m.submobjects:
            if m.get_left()[0]<-config.frame_width/2 or m.get_right()[0]>config.frame_width/2 or m.get_top()[1]>4 or m.get_bottom()[1]<-4:
                if len(violations)<20: violations.append('Out-of-bounds element at '+str(round(t,2)))
def checked(self,t):
    original(self,t)
    check_bounds(self,t)
Scene.update_to_time=checked
scene=GeneratedScene()
try:
    scene.render()
    check_bounds(scene, scene.time)
finally:
    with open('/work/bounds.json','w') as f: json.dump(violations,f)
"""
    (generated / "runner.py").write_text(runner, encoding="utf-8")
    # Logs and normalized artifacts live outside /work. Generated symlinks can
    # never turn a later parent write into a write to an arbitrary host file.
    run_logged(
        command, cwd=work, env={"PATH": "/usr/bin:/bin"},
        log=work / "render.log", timeout=150,
    )
    clips = []
    entries = 0
    media_root = generated / "media"
    if media_root.is_symlink():
        raise RuntimeError("Renderer media directory must not be a symlink")
    pending = [(media_root, 0)] if media_root.exists() else []
    while pending:
        current, depth = pending.pop()
        if depth > 5:
            raise RuntimeError("Renderer exceeded its artifact count or depth limit")
        # scandir streams directory entries; os.walk/glob first allocate a list
        # that could itself exhaust host memory for adversarial output trees.
        with os.scandir(current) as children:
            for child in children:
                entries += 1
                if entries > 1024:
                    raise RuntimeError("Renderer exceeded its artifact count or depth limit")
                if child.is_symlink():
                    raise RuntimeError("Renderer media directory must not contain symlinks")
                if child.is_dir(follow_symlinks=False):
                    pending.append((Path(child.path), depth + 1))
                elif child.name == "clip.mp4":
                    clips.append(Path(child.path))
    if not clips:
        raise RuntimeError("Renderer produced no clip")
    if len(clips) != 1:
        raise RuntimeError("Renderer produced ambiguous clips")
    raw = copy_sandbox_file(clips[0], generated, work / "raw.mp4", limit=512 * 1024**2)
    bounds_path = copy_sandbox_file(
        generated / "bounds.json", generated, work / "bounds.json", limit=64 * 1024,
    )
    bounds = json.loads(bounds_path.read_text())
    if not isinstance(bounds, list) or len(bounds) > 20 or any(
        not isinstance(item, str) or len(item) > 300 for item in bounds
    ):
        raise RuntimeError("Renderer produced invalid bounds metadata")
    return raw


class ManimRenderer:
    def __init__(self, root: Path, client=None, attempts=3, *, allow_fallback=True, vision_repair=True):
        if not 1 <= attempts <= 5:
            raise ValueError("Attempts must be between 1 and 5")
        self.root, self.client, self.attempts = root.resolve(), client, attempts
        self.allow_fallback, self.vision_repair = allow_fallback, vision_repair

    def render(self, scene_spec: SceneSpec, style: StyleContract) -> Path:
        scene = scene_spec
        if scene.mode == "generated" and self.client is None and not self.allow_fallback:
            raise RuntimeError("Custom animation provider is unavailable")
        root = self.root / scene.id
        root.mkdir(parents=True, exist_ok=True)
        history = []
        prompt = (
            PROMPT
            + "\nSCENE: "
            + scene.model_dump_json()
            + "\nSTYLE: "
            + style.model_dump_json()
        )
        code = None
        for attempt in range(self.attempts + int(self.allow_fallback)):
            is_fallback = (
                scene.mode == "template"
                or self.client is None
                or attempt == self.attempts
            )
            work = root / f"attempt-{attempt + 1}"
            work.mkdir()
            frames = []
            try:
                if is_fallback:
                    code = fallback(scene, style)
                elif code is None:
                    code = clean_code(self.client.complete(prompt))
                (work / "scene.py").write_text(code)
                raw = sandbox_render(work, style)
                raw_duration = float(probe(raw, isolated=True)["format"]["duration"])
                timing_errors = (
                    []
                    if abs(raw_duration - scene.duration) <= 0.3
                    else [f"Expected {scene.duration}s but generated {raw_duration}s"]
                )
                clip = normalize(raw, work / "clip.mp4", style, scene.duration, isolated=True)
                errors, frames = validate(clip, style, scene.duration)
                errors += timing_errors
                errors += json.loads((work / "bounds.json").read_text())
                if errors:
                    raise RuntimeError("; ".join(errors))
                history.append(
                    {
                        "attempt": attempt + 1,
                        "fallback": is_fallback and scene.mode != "template",
                        "template": is_fallback,
                        "status": "ok",
                    }
                )
                (root / "report.json").write_text(json.dumps(history, indent=2))
                return clip
            except Exception as exc:
                # Provider errors can include request details: persist only their type/status.
                error = (
                    str(exc)
                    if isinstance(exc, (RuntimeError, ValueError, SyntaxError))
                    else type(exc).__name__
                )
                history.append(
                    {
                        "attempt": attempt + 1,
                        "fallback": is_fallback and scene.mode != "template",
                        "template": is_fallback,
                        "status": "failed",
                        "error": error[-6000:],
                    }
                )
                (root / "report.json").write_text(json.dumps(history, indent=2))
                if is_fallback:
                    raise RuntimeError(
                        f"Deterministic fallback failed: {error}"
                    ) from exc
                if attempt + 1 < self.attempts and code is not None:
                    try:
                        # A pure duration mismatch has no visual diagnosis to make;
                        # reserve the scarce vision call for actual frame failures.
                        if error.startswith("Expected ") and "but generated " in error and ";" not in error:
                            diagnosis = "Adjust play/wait run_time values to meet the requested duration exactly."
                        elif "Traceback" in error or "SyntaxError" in error or "TypeError" in error:
                            diagnosis = "Fix the Python/Manim API error in the traceback; preserve the requested visual."
                        elif not self.vision_repair:
                            diagnosis = "Fix the reported validation error; preserve the requested visual mechanism."
                        else:
                            diagnosis = self.client.complete(
                                "Diagnose this Manim failure briefly. " + error[-4000:],
                                image=frames[1] if frames else None,
                                vision=True,
                            )
                        code = clean_code(
                            self.client.complete(
                                prompt
                                + "\nPrevious code:\n"
                                + (code or "")
                                + "\nFailure: "
                                + error[-4000:]
                                + "\nDiagnosis: "
                                + diagnosis
                                + "\nReturn corrected complete code."
                            )
                        )
                    except Exception as repair_error:
                        history.append(
                            {
                                "status": "repair_unavailable",
                                "error": type(repair_error).__name__,
                            }
                        )
                        (root / "report.json").write_text(json.dumps(history, indent=2))
                        if not self.allow_fallback:
                            break
                        code = None
        raise RuntimeError("Custom animation failed its bounded attempts; no fallback was rendered")
