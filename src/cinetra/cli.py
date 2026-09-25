import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from .contracts import SceneSpec, Storyboard
from .manim_backend import ManimRenderer
from .media import compose, probe
from .nim import NIMClient


def digest(board):
    payload = board.approval_json() if hasattr(board, "approval_json") else board.model_dump_json()
    return hashlib.sha256(payload.encode()).hexdigest()


def load_board(job):
    return Storyboard.model_validate_json((job / "storyboard.json").read_text())


def render_job(job, *, offline=False, max_calls=8, on_progress=None):
    board = load_board(job)
    approval = json.loads((job / "approval.json").read_text())
    if approval["sha256"] != digest(board):
        raise ValueError("Storyboard changed after approval. Review and approve again.")
    if (job / "output.mp4").exists():
        raise ValueError(
            "This job already has output. Create a new job to render again."
        )
    client = None
    if not offline and any(s.mode == "generated" for s in board.scenes):
        client = NIMClient(max_calls=max_calls)
    clips = []
    run_dir = job / ("render-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f"))
    for index, scene in enumerate(board.scenes):
        if on_progress:
            on_progress(
                index,
                len(board.scenes),
                f"Rendering scene {index + 1} of {len(board.scenes)}…",
            )
        print(f"Rendering {scene.id} with {scene.backend}...", flush=True)
        if scene.backend == "manim":
            renderer = ManimRenderer(run_dir, client)
        else:
            from .revideo_backend import RevideoRenderer

            renderer = RevideoRenderer(run_dir)
        clips.append(renderer.render(scene, board.style))
    if on_progress:
        on_progress(
            len(board.scenes),
            len(board.scenes),
            "Putting the finishing touches on your video…",
        )
    compose(clips, job / "output.mp4", board.style)
    (job / "manifest.json").write_text(
        json.dumps(
            {
                "clips": [str(p) for p in clips],
                "llm_calls": client.calls if client else 0,
                "metered_video_cost_usd": 0,
                "offline": offline,
                "output": probe(job / "output.mp4"),
            },
            indent=2,
        )
    )
    return job / "output.mp4"


def main():
    parser = argparse.ArgumentParser(
        description="Cinetra: deterministic-first video compiler"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    draft = commands.add_parser(
        "draft",
        help="Create a single-scene storyboard for review (no render or API call)",
    )
    draft.add_argument("prompt")
    draft.add_argument("--title", default="Ideas into motion")
    draft.add_argument("--duration", type=float, default=6)
    draft.add_argument("--job", type=Path, required=True)
    draft.add_argument("--template", action="store_true")
    imp = commands.add_parser(
        "import", help="Import a hand-authored multi-scene storyboard"
    )
    imp.add_argument("file", type=Path)
    imp.add_argument("--job", type=Path, required=True)
    for name in ("review", "approve", "render"):
        command = commands.add_parser(name)
        command.add_argument("job", type=Path)
        if name == "approve":
            command.add_argument(
                "--yes",
                action="store_true",
                help="Record your explicit approval of the displayed storyboard",
            )
        if name == "render":
            command.add_argument(
                "--offline",
                action="store_true",
                help="Use known-good templates only, without API calls",
            )
            command.add_argument("--max-calls", type=int, default=8)
    commands.add_parser("doctor")
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            import os

            for name in ("ffmpeg", "ffprobe", "bwrap", "node"):
                print(f"{name}: {shutil.which(name) or 'MISSING'}")
            print(
                "NVIDIA key:",
                "available"
                if os.getenv("NVIDIA_KEY") or os.getenv("NVIDIA_NIM_API_KEY")
                else "missing",
            )
            return
        job = args.job.resolve()
        if args.command in ("draft", "import"):
            board = (
                Storyboard.model_validate_json(args.file.read_text())
                if args.command == "import"
                else Storyboard(
                    scenes=(
                        SceneSpec(
                            id="scene-01",
                            prompt=args.prompt,
                            title=args.title,
                            duration=args.duration,
                            mode="template" if args.template else "generated",
                        ),
                    )
                )
            )
            job.mkdir(parents=True, exist_ok=False)
            (job / "storyboard.json").write_text(board.model_dump_json(indent=2))
            print(
                f"Storyboard saved: {job}/storyboard.json\nReview with: cinetra review {job}"
            )
        elif args.command in ("review", "approve"):
            board = load_board(job)
            print(board.model_dump_json(indent=2))
            print(
                "Metered video cost: $0. Generated mode uses limited NIM credits; local compute may have hosting costs."
            )
            if args.command == "approve":
                if (
                    not args.yes
                    and input(
                        "Approve this storyboard and its backend choices? [y/N] "
                    ).lower()
                    != "y"
                ):
                    return
                (job / "approval.json").write_text(
                    json.dumps(
                        {
                            "sha256": digest(board),
                            "approved_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                )
                print(
                    "Approved. Rendering will now run without further approval gates."
                )
        else:
            print(render_job(job, offline=args.offline, max_calls=args.max_calls))
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
