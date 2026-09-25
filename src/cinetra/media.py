import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from .contracts import StyleContract
from .process import run_captured


def run(args, timeout=180):
    p = run_captured(args, timeout=timeout)
    if p.returncode:
        raise RuntimeError(p.stderr[-6000:] or p.stdout[-6000:])
    return p.stdout


def copy_sandbox_file(source: Path, root: Path, destination: Path, *, limit: int):
    """Copy a bounded regular artifact after its sandbox has exited.

    Never follow a symlink (including an ancestor) left by generated code into
    the host filesystem. The destination must be in a trusted parent directory
    that was not mounted writable for the producer.
    """
    relative = source.relative_to(root)
    if not relative.parts or ".." in relative.parts or not stat.S_ISDIR(root.lstat().st_mode):
        raise RuntimeError("Sandbox artifact is outside its trusted root")
    current = root
    for part in relative.parts[:-1]:
        current = current / part
        if not stat.S_ISDIR(current.lstat().st_mode):
            raise RuntimeError("Sandbox artifact has an unsafe parent directory")
    metadata = source.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
        raise RuntimeError("Sandbox artifact must be a bounded regular file")
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_size > limit:
            raise RuntimeError("Sandbox artifact must be a bounded regular file")
        with destination.open("xb") as output:
            remaining = limit
            while chunk := stream.read(min(1024 * 1024, remaining + 1)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise RuntimeError("Sandbox artifact exceeded its size limit")
                output.write(chunk)
    return destination


def _isolated_media(args, source: Path, destination: Path | None = None):
    """Decode generated media in a fresh sandbox, without host file/network access."""
    executable = shutil.which(str(args[0]))
    if executable is None:
        raise RuntimeError(f"Missing media executable: {args[0]}")
    source = source.absolute()
    if not stat.S_ISREG(source.lstat().st_mode):
        raise RuntimeError("Media input must be a regular file")
    interpreter = Path(sys.executable).resolve()
    # This process is separate from generated Python: it cannot change these
    # resource limits, the input mount, or the trusted output directory.
    launcher = (
        "import os,resource,sys;"
        "resource.setrlimit(resource.RLIMIT_CPU,(120,120));"
        "resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3));"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(512*1024**2,512*1024**2));"
        "os.execv(sys.argv[1],sys.argv[1:])"
    )
    with tempfile.TemporaryDirectory(prefix=".media-", dir=source.parent) as temporary:
        output_dir = Path(temporary)
        command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
        runtime_paths = dict.fromkeys([
            "/usr", "/lib", "/lib64", "/etc/ld.so.cache",
            str(Path(sys.base_prefix).resolve()), str(interpreter.parent.parent),
        ])
        # Debian/Ubuntu BLAS and LAPACK sonames point through two alternatives
        # entries under /etc. Bind just those library aliases, never all /etc.
        for pattern in ("libblas.so.3-*", "liblapack.so.3-*"):
            for alias in Path("/etc/alternatives").glob(pattern):
                if alias.is_file():
                    runtime_paths[str(alias)] = None
        for path in runtime_paths:
            if Path(path).exists():
                command.extend(["--ro-bind", path, path])
        command.extend([
            "--ro-bind", executable, executable,
            "--ro-bind", str(source), "/input.mp4",
            "--bind", str(output_dir), "/output",
            "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/output",
            "--setenv", "PATH", "/usr/bin:/bin",
            "--setenv", "LANG", "C.UTF-8",
            "--setenv", "OPENBLAS_NUM_THREADS", "1",
            str(interpreter), "-I", "-S", "-c", launcher, executable,
            *[str(arg) for arg in args[1:]],
        ])
        result = run_captured(command, timeout=180, env={"PATH": "/usr/bin:/bin"})
        if result.returncode:
            raise RuntimeError(result.stderr[-6000:] or "Isolated media inspection failed")
        if destination is not None:
            copy_sandbox_file(
                output_dir / "result.mp4", output_dir, destination, limit=512 * 1024**2,
            )
        return result.stdout


def probe(path, *, isolated=False):
    if isolated:
        return json.loads(_isolated_media([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
            "-show_streams", "-show_format", "-of", "json", "/input.mp4",
        ], Path(path)))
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


def normalize(source, destination, style, duration, *, isolated=False):
    args = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *(["-protocol_whitelist", "file", "-f", "mov"] if isolated else []),
            "-i",
            "/input.mp4" if isolated else source,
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
            "/output/result.mp4" if isolated else destination,
        ]
    if isolated:
        _isolated_media(args, Path(source), Path(destination))
    else:
        run(args)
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
