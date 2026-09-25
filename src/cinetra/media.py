import json
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from .contracts import StyleContract


def run(args, timeout=180):
    p = subprocess.run(
        [str(a) for a in args], capture_output=True, text=True, timeout=timeout
    )
    if p.returncode:
        raise RuntimeError(p.stderr[-6000:] or p.stdout[-6000:])
    return p.stdout


def probe(path):
    return json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                path,
            ]
        )
    )


def normalize(source, destination, style, duration):
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            source,
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            f"scale={style.width}:{style.height}:force_original_aspect_ratio=decrease,pad={style.width}:{style.height}:(ow-iw)/2:(oh-ih)/2:color={style.background},setsar=1,fps={style.fps},tpad=stop_mode=clone:stop_duration={duration}",
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            destination,
        ]
    )
    return destination


def validate(path: Path, style: StyleContract, duration: float):
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    errors = []
    if (v["width"], v["height"]) != (style.width, style.height):
        errors.append("Wrong resolution")
    n, d = map(int, v["avg_frame_rate"].split("/"))
    if abs(n / d - style.fps) > 0.01:
        errors.append("Wrong fps")
    if abs(float(info["format"]["duration"]) - duration) > 0.2:
        errors.append("Wrong duration")
    frames = []
    bg = np.array([int(style.background[i : i + 2], 16) for i in (1, 3, 5)])
    for i, fraction in enumerate((0.2, 0.5, 0.8)):
        frame = path.parent / f"frame-{i}.png"
        run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                str(duration * fraction),
                "-i",
                path,
                "-frames:v",
                "1",
                frame,
            ]
        )
        pixels = np.asarray(Image.open(frame).convert("RGB")).astype(float)
        visible = np.max(abs(pixels - bg), axis=2) > 30
        if visible.mean() < 0.001 or pixels.std() < 1:
            errors.append(f"Blank frame at {fraction:.0%}")
        frames.append(frame)
    return errors, frames


def compose(clips, output, style):
    if not clips:
        raise ValueError("No clips")
    # Use individual inputs rather than a concat text file with path escaping hazards.
    args = ["ffmpeg", "-y", "-v", "error"]
    for clip in clips:
        args.extend(["-i", str(clip)])
    streams = "".join(f"[{i}:v:0][{i}:a:0]" for i in range(len(clips)))
    args.extend(
        [
            "-filter_complex",
            f"{streams}concat=n={len(clips)}:v=1:a=1[v][a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            str(style.audio_sample_rate),
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    run(args, timeout=600)
    return output
