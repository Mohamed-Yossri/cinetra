"""Local narration, illustration, music and FFmpeg composition for lessons."""

import hashlib
import html
import json
import math
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .education import LessonPlan
from .media import probe


USER_AGENT = "Cinetra/0.2 (educational video tool; https://github.com/Mohamed-Yossri/cinetra)"
ALLOWED_LICENSES = {"Public domain", "CC0", "CC BY 4.0", "CC BY 3.0"}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def _wrap(draw, text, font, max_width):
    lines, current = [], ""
    for word in text.split():
        test = f"{current} {word}".strip()
        if current and draw.textbbox((0, 0), test, font=font)[2] > max_width:
            lines.append(current)
            current = word
        else:
            current = test
    if current:
        lines.append(current)
    return lines


def licensed_image(query: str, destination: Path, *, transparent=False) -> dict | None:
    """Fetch only an image with known reuse terms; record original file provenance."""
    specific_terms = [word.lower() for word in re.findall(r"[A-Za-z]{3,}", query)]
    if transparent and len(specific_terms) < 2:
        return None
    params = {
        "action": "query", "generator": "search", "gsrsearch": query + (" transparent png filetype:bitmap" if transparent else " filetype:bitmap"),
        "gsrnamespace": 6, "gsrlimit": 8, "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime", "iiurlwidth": 1600, "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=12) as response:
            pages = json.load(response).get("query", {}).get("pages", {})
        for page in pages.values():
            info = page.get("imageinfo", [{}])[0]
            if transparent and any(word in page.get("title", "").lower() for word in ("logo", "seal", "emblem", "icon")):
                continue
            if transparent and not all(term in page.get("title", "").lower() for term in specific_terms):
                continue
            license_name = html.unescape(info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", ""))
            accepted_mimes = ("image/png",) if transparent else ("image/jpeg", "image/png", "image/webp")
            if license_name not in ALLOWED_LICENSES or info.get("mime") not in accepted_mimes:
                continue
            source = info.get("thumburl") or info.get("url")
            if not source or not source.startswith("https://upload.wikimedia.org/"):
                continue
            req = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as response:
                data = response.read(10_000_001)
            if len(data) > 10_000_000:
                continue
            destination.write_bytes(data)
            with Image.open(destination) as picture:
                picture.verify()
            with Image.open(destination) as picture:
                if min(picture.size) < 400:
                    continue
                if transparent:
                    if picture.mode not in ("RGBA", "LA", "P"):
                        continue
                    alpha = picture.convert("RGBA").getchannel("A")
                    if alpha.getextrema()[0] > 160:
                        continue
            return {"title": page["title"], "url": info.get("descriptionurl", ""), "license": license_name,
                    "license_url": info.get("extmetadata", {}).get("LicenseUrl", {}).get("value", ""),
                    "artist": re.sub("<[^>]+>", "", info.get("extmetadata", {}).get("Artist", {}).get("value", ""))[:180],
                    "modifications": "Resized, cropped or animated for the video"}
    except (OSError, ValueError, KeyError):
        return None
    return None


def _hex(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _icon(keyword: str, color: tuple[int, int, int], path: Path):
    """Transparent illustrative motif. Precise factual diagrams use the diagram route."""
    im = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    accent = (*color, 255)
    pale = (*color, 75)
    lower = keyword.lower()
    if any(x in lower for x in ("planet", "space", "earth", "orbit", "moon", "sun")):
        d.ellipse((90, 90, 330, 330), fill=accent)
        d.arc((25, 145, 395, 275), 5, 175, fill="white", width=9)
        d.ellipse((65, 198, 84, 217), fill="white")
    elif any(x in lower for x in ("atom", "quantum", "molecule", "particle")):
        for angle in (0, 60, 120):
            layer = Image.new("RGBA", im.size)
            ImageDraw.Draw(layer).ellipse((55, 150, 365, 270), outline=accent, width=10)
            im.alpha_composite(layer.rotate(angle, resample=Image.Resampling.BICUBIC))
        d = ImageDraw.Draw(im)
        d.ellipse((181, 181, 239, 239), fill="white")
    elif any(x in lower for x in ("cell", "biology", "organism", "microbe")):
        d.ellipse((56, 56, 364, 364), fill=pale, outline=accent, width=12)
        d.ellipse((150, 151, 270, 270), fill=accent)
        for x, y in ((107, 125), (300, 134), (121, 296), (293, 287)):
            d.ellipse((x - 15, y - 15, x + 15, y + 15), fill="white")
    else:
        d.rounded_rectangle((80, 80, 340, 340), radius=65, fill=pale, outline=accent, width=12)
        d.ellipse((171, 171, 249, 249), fill=accent)
        for x, y in ((210, 42), (378, 210), (210, 378), (42, 210)):
            d.line((210, 210, x, y), fill=accent, width=9)
            d.ellipse((x - 13, y - 13, x + 13, y + 13), fill="white")
    im.save(path)


def _prepare_cutout(source: Path, destination: Path):
    with Image.open(source) as raw:
        im = ImageOps.contain(raw.convert("RGBA"), (420, 420), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
        canvas.alpha_composite(im, ((420 - im.width) // 2, (420 - im.height) // 2))
        canvas.save(destination)


def draw_beat(plan: LessonPlan, beat, index: int, photo: Path | None, destination: Path, icon_path: Path):
    w, h = plan.style.width, plan.style.height
    bg = _hex(plan.style.background)
    fg = _hex(plan.style.foreground)
    accent = _hex(plan.style.accent)
    canvas = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(canvas)
    for n in range(9):
        x = (n * 211 + index * 73) % w
        y = (n * 137 + index * 97) % h
        draw.ellipse((x - 95, y - 95, x + 95, y + 95), outline=(*accent,), width=2)
    if photo and photo.exists():
        with Image.open(photo) as raw:
            picture = ImageOps.exif_transpose(raw).convert("RGB")
            fill = ImageOps.fit(picture, (w, h), method=Image.Resampling.LANCZOS)
            fill = fill.filter(ImageFilter.GaussianBlur(30))
            canvas = Image.blend(canvas, fill, 0.36)
            picture.thumbnail((690, 470), Image.Resampling.LANCZOS)
            x, y = 540 + (690 - picture.width) // 2, 118 + (470 - picture.height) // 2
            canvas.paste(picture, (x, y))
            draw = ImageDraw.Draw(canvas)
            draw.rounded_rectangle((x - 4, y - 4, x + picture.width + 4, y + picture.height + 4), radius=5, outline=accent, width=4)
    elif beat.visual == "diagram":
        cx, cy = 930, 350
        lower = beat.visual_prompt.lower()
        if any(word in lower for word in ("orbit", "planet", "solar", "gravity")):
            draw.ellipse((cx - 180, cy - 180, cx + 180, cy + 180), outline=accent, width=6)
            draw.ellipse((cx - 65, cy - 65, cx + 65, cy + 65), fill=accent)
            draw.ellipse((cx + 154, cy - 23, cx + 205, cy + 28), fill=fg)
        elif any(word in lower for word in ("wave", "sound", "light", "frequency")):
            points = [(560 + x, 350 + int(90 * math.sin(x / 35))) for x in range(700)]
            draw.line(points, fill=accent, width=9, joint="curve")
        else:
            nodes = [(700, 350), (930, 245), (1090, 400)]
            for a, b in zip(nodes, nodes[1:]):
                draw.line((a, b), fill=accent, width=8)
            for j, (x, y) in enumerate(nodes):
                draw.ellipse((x - 42, y - 42, x + 42, y + 42), fill=accent, outline=fg, width=4)
                draw.text((x, y), str(j + 1), anchor="mm", font=_font(32, True), fill=bg)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((74, 67, 263, 104), radius=18, fill=accent)
    draw.text((89, 75), f"CHAPTER {index + 1:02d}", font=_font(17, True), fill=bg)
    heading = _wrap(draw, beat.heading, _font(54, True), 520)
    y = 150
    for line in heading[:4]:
        draw.text((74, y), line, font=_font(54, True), fill=fg)
        y += 70
    draw.line((74, 610, 1206, 610), fill=accent, width=4)
    draw.text((74, 629), plan.title[:62], font=_font(20), fill=fg)
    draw.text((1206, 629), f"{index + 1:02d} / {len(plan.beats):02d}", anchor="ra", font=_font(20, True), fill=fg)
    canvas.save(destination)
    _icon(beat.visual_prompt, accent, icon_path)


def synthesize_voice(plan: LessonPlan, directory: Path) -> list[tuple[Path, float]]:
    from kokoro_onnx import Kokoro

    model_dir = Path(__file__).resolve().parents[2] / "data/models/kokoro"
    model = model_dir / "kokoro-v1.0.onnx"
    voices = model_dir / "voices-v1.0.bin"
    if not model.exists() or not voices.exists():
        raise RuntimeError("Kokoro model files are missing; run scripts/setup-education.sh")
    kokoro = Kokoro(str(model), str(voices))
    result = []
    for index, beat in enumerate(plan.beats):
        samples, rate = kokoro.create(beat.narration, voice=plan.voice, speed=1.0)
        if len(samples) < rate // 2:
            raise RuntimeError(f"Narration for {beat.id} is unexpectedly short")
        wav = directory / f"voice-{index:02d}.wav"
        sf.write(wav, samples, rate)
        result.append((wav, len(samples) / rate + 0.45))
    return result


def generate_music(duration: float, mood: str, destination: Path, sample_rate=24000):
    """Rights-clear procedural instrumental bed, deterministic for a given mood."""
    arrangements = {
        "curious": (220.0, (1, 1.25, 1.5), 96, .025),
        "warm": (196.0, (1, 1.25, 1.5), 74, .013),
        "cinematic": (174.61, (1, 1.2, 1.5), 68, .035),
        "calm": (261.63, (1, 1.25, 1.5), 55, .004),
    }
    root, intervals, bpm, pluck_level = arrangements[mood]
    total = int(duration * sample_rate)
    with sf.SoundFile(destination, "w", samplerate=sample_rate, channels=1, subtype="PCM_16") as out:
        for start in range(0, total, sample_rate * 8):
            count = min(sample_rate * 8, total - start)
            t = (start + np.arange(count, dtype=np.float32)) / sample_rate
            sound = np.zeros(count, np.float32)
            for n, interval in enumerate(intervals):
                freq = root * interval / (2 if n == 0 else 1)
                sound += (0.12 / (n + 1)) * np.sin(2 * np.pi * freq * t + .4 * np.sin(2 * np.pi * .08 * t))
            beat = (t * bpm / 60) % 1
            notes = np.array(intervals)[((t * bpm / 60).astype(np.int32) // 2) % 3]
            pluck = pluck_level * np.exp(-7 * beat) * np.sin(2 * np.pi * root * notes * 2 * t)
            sound += pluck
            pulse = .78 + .22 * np.sin(2 * np.pi * (.09 if mood == "calm" else .12) * t) ** 2
            fade = np.minimum(1, np.minimum(t / 2, (duration - t) / 2)).clip(0, 1)
            out.write((sound * pulse * fade).clip(-1, 1))


def _run(args):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])


def _srt_time(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def render_lesson(plan: LessonPlan, directory: Path, on_progress=None, diagram_client=None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    voices = synthesize_voice(plan, directory)
    clips, sources, subtitles, cursor, fallback_count, missing_assets = [], [], [], 0.0, 0, 0
    for index, (beat, (voice, duration)) in enumerate(zip(plan.beats, voices)):
        if on_progress:
            on_progress(index, len(plan.beats), f"Rendering visual {index + 1} of {len(plan.beats)}…")
        photo = directory / f"asset-{index:02d}.img"
        source = licensed_image(beat.search_term, photo, transparent=beat.visual == "cutout") if beat.visual in ("image", "cutout") else None
        if source:
            sources.append({"beat": beat.id, **source})
        else:
            photo = None
            if beat.visual in ("image", "cutout"):
                missing_assets += 1
        card, icon = directory / f"card-{index:02d}.png", directory / f"icon-{index:02d}.png"
        draw_beat(plan, beat, index, photo if beat.visual == "image" else None, card, icon)
        if beat.visual == "cutout" and photo:
            _prepare_cutout(photo, icon)
        clip = directory / f"clip-{index:02d}.mp4"
        manim_source = None
        if beat.renderer == "manim" and diagram_client is not None and 2 <= duration <= 60:
            from .contracts import SceneSpec
            from .manim_backend import ManimRenderer

            scene = SceneSpec(id=beat.id, title=beat.heading, prompt=(
                beat.visual_prompt + "\nNarration context: " + beat.narration +
                "\nMake the mechanism visually accurate and readable without relying on audio."
            ), duration=duration, backend="manim", mode="generated")
            try:
                candidate = ManimRenderer(directory / "manim", diagram_client, attempts=3).render(scene, plan.style)
                report = json.loads((directory / "manim" / beat.id / "report.json").read_text())
                if not report[-1].get("fallback"):
                    manim_source = candidate
                else:
                    fallback_count += 1
            except Exception:
                fallback_count += 1
        if manim_source:
            _run(["ffmpeg", "-y", "-v", "error", "-i", str(manim_source), "-i", str(voice),
                  "-map", "0:v:0", "-map", "1:a:0", "-af", "apad=pad_dur=0.45,aresample=48000",
                  "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                  "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", str(clip)])
            clips.append(clip)
            # Keep the same caption and timeline logic below.
        else:
            _render_card_clip(plan, beat, card, icon, voice, duration, clip)
            clips.append(clip)
        # Sentence-sized captions remain readable. TTS fixes beat boundaries;
        # intra-beat timing is estimated from spoken word counts.
        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", beat.narration) if part.strip()]
        words = sum(len(part.split()) for part in sentences)
        spoken = duration - .45
        elapsed = 0.0
        for part in sentences:
            part_duration = spoken * len(part.split()) / words
            subtitles.append(f"{len(subtitles) + 1}\n{_srt_time(cursor + elapsed)} --> {_srt_time(cursor + elapsed + part_duration)}\n{part}\n")
            elapsed += part_duration
        cursor += duration
    if on_progress:
        on_progress(len(plan.beats), len(plan.beats), "Mixing narration and music…")
    concat = directory / "clips.txt"
    concat.write_text("".join(f"file '{clip.name}'\n" for clip in clips))
    joined = directory / "joined.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(joined)])
    music = directory / "music.wav"
    generate_music(cursor, plan.music_mood, music)
    output = directory / "output.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-i", str(music),
          "-filter_complex", "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice];[1:a]volume=0.22,aresample=48000[bed];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
          "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(output)])
    srt = "\n".join(subtitles)
    (directory / "captions.srt").write_text(srt)
    (directory / "captions.vtt").write_text("WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", srt))
    (directory / "manifest.json").write_text(json.dumps({
        "kind": "education", "sources": sources, "llm_calls": getattr(diagram_client, "calls", 0),
        "manim_fallback_count": fallback_count, "asset_fallback_count": missing_assets, "metered_video_cost_usd": 0,
        "music": "procedurally generated instrumental", "voice": "Kokoro ONNX", "output": probe(output),
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }, indent=2))
    return output


def _render_card_clip(plan, beat, card, icon, voice, duration, clip):
        frames = math.ceil(duration * plan.style.fps)
        filters = (
            f"[0:v]zoompan=z='min(zoom+0.00035,1.075)':d={frames}:"
            f"s={plan.style.width}x{plan.style.height}:fps={plan.style.fps},format=yuv420p[bg];"
            "[1:v]format=rgba,scale=250:250,fade=t=in:st=0.5:d=0.4:alpha=1[fg];"
            "[bg][fg]overlay=x='930+12*sin(t*2)':y='340+9*sin(t*1.4)':shortest=1[v]"
        ) if beat.visual == "cutout" else (
            f"[0:v]zoompan=z='min(zoom+0.00035,1.075)':d={frames}:"
            f"s={plan.style.width}x{plan.style.height}:fps={plan.style.fps},format=yuv420p[v]"
        )
        args = ["ffmpeg", "-y", "-v", "error", "-framerate", str(plan.style.fps), "-loop", "1", "-i", str(card)]
        if beat.visual == "cutout":
            args += ["-framerate", str(plan.style.fps), "-loop", "1", "-i", str(icon)]
        args += ["-i", str(voice), "-filter_complex", filters, "-map", "[v]", "-map", f"{2 if beat.visual == 'cutout' else 1}:a:0",
                 "-af", "apad=pad_dur=0.45,aresample=48000", "-t", f"{duration:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", str(clip)]
        _run(args)
