"""Local narration, illustration, music and FFmpeg composition for lessons."""

import hashlib
import html
import json
import math
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .education import LessonPlan
from .captions import CaptionTrack, caption_cues
from .media import probe
from .process import run_captured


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
        if draw.textbbox((0, 0), test, font=font)[2] > max_width:
            if current:
                lines.append(current)
                current = ""
            for char in word:
                if current and draw.textbbox((0, 0), current + char, font=font)[2] > max_width:
                    lines.append(current)
                    current = ""
                current += char
        else:
            current = test
    if current:
        lines.append(current)
    return lines


def _fit_text(draw, text, width, height, *, size=52, minimum=22, bold=False):
    for candidate in range(size, minimum - 1, -1):
        font = _font(candidate, bold)
        lines = _wrap(draw, text, font, width)
        leading = math.ceil(candidate * 1.28)
        if len(lines) * leading <= height:
            return font, lines, leading
    raise ValueError("Text cannot fit inside its safe visual area")


class _CommonsRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme != "https" or parsed.hostname not in ("commons.wikimedia.org", "upload.wikimedia.org"):
            raise ValueError("Image redirect left Wikimedia")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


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
        opener = urllib.request.build_opener(_CommonsRedirects())
        with opener.open(request, timeout=12) as response:
            raw = response.read(512_001)
        if len(raw) > 512_000:
            return None
        pages = json.loads(raw).get("query", {}).get("pages", {})
        for page in sorted(pages.values(), key=lambda page: page.get("index", 999)):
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
            with opener.open(req, timeout=20) as response:
                data = response.read(10_000_001)
            if len(data) > 10_000_000:
                continue
            destination.write_bytes(data)
            with Image.open(destination) as picture:
                if picture.width * picture.height > 25_000_000:
                    continue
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
            description_url = info.get("descriptionurl", "")
            license_url = info.get("extmetadata", {}).get("LicenseUrl", {}).get("value", "")
            if not description_url.startswith("https://commons.wikimedia.org/wiki/"):
                continue
            license_link = urllib.parse.urlsplit(license_url)
            if license_link.scheme not in ("https", "http") or license_link.hostname not in ("creativecommons.org", "www.creativecommons.org"):
                license_url = description_url
            return {"title": page["title"], "url": description_url, "license": license_name,
                    "license_url": license_url, "download_url": source,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "artist": html.unescape(re.sub("<[^>]+>", "", info.get("extmetadata", {}).get("Artist", {}).get("value", ""))),
                    "modifications": "Resized, cropped or animated for the video"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Image.DecompressionBombError):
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
    # Lay out on a fixed design canvas, then scale as one unit. Text always has
    # its own safe area; decorative artwork never crosses it.
    w, h = 1280, 720
    bg = _hex(plan.style.background)
    fg = _hex(plan.style.foreground)
    accent = _hex(plan.style.accent)
    canvas = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(canvas)
    panel = tuple(round(a * .10 + b * .90) for a, b in zip(fg, bg))
    draw.rounded_rectangle((650, 132, 1206, 570), radius=26, fill=panel)
    if photo and photo.exists():
        with Image.open(photo) as raw:
            picture = ImageOps.exif_transpose(raw).convert("RGB")
            picture.thumbnail((516, 398), Image.Resampling.LANCZOS)
            x, y = 670 + (516 - picture.width) // 2, 152 + (398 - picture.height) // 2
            canvas.paste(picture, (x, y))
            draw = ImageDraw.Draw(canvas)
    elif beat.labels:
        # Preserve the reviewed concepts even if a structured animation fails.
        # A list makes no unverified spatial/causal relationship claims.
        row_height = min(92, 370 // len(beat.labels))
        top = 160 + (370 - row_height * len(beat.labels)) // 2
        for label_index, label in enumerate(beat.labels):
            y = top + label_index * row_height
            draw.ellipse((680, y + 22, 690, y + 32), fill=accent)
            font, lines, leading = _fit_text(draw, label, 470, row_height - 10, size=28, minimum=18)
            for line_index, line in enumerate(lines):
                draw.text((708, y + line_index * leading), line, font=font, fill=fg)
    elif beat.visual != "cutout":
        # A failed quantitative diagram must not become an invented mechanism.
        # Neutral typography is an honest fallback until a diagram is validated.
        draw.ellipse((846, 245, 1008, 407), outline=accent, width=5)
        draw.text((927, 326), f"{index + 1:02d}", anchor="mm", font=_font(64, True), fill=fg)
        draw.text((927, 452), "KEY IDEA", anchor="mm", font=_font(18, True), fill=accent)
    draw = ImageDraw.Draw(canvas)
    draw.line((74, 72, 116, 72), fill=accent, width=5)
    label = "CURIOUS? LET'S FIND OUT" if plan.mode == "fun" else "ONE IDEA AT A TIME"
    draw.text((132, 60), label, font=_font(17, True), fill=accent)
    heading_font, heading, leading = _fit_text(draw, beat.heading, 500, 330, bold=True)
    y = 165 + max(0, (300 - len(heading) * leading) // 2)
    for line in heading:
        draw.text((74, y), line, font=heading_font, fill=fg)
        y += leading
    draw.line((74, 610, 1206, 610), fill=accent, width=4)
    title_font, title_lines, _ = _fit_text(draw, plan.title, 950, 48, size=20, minimum=12)
    for line_index, line in enumerate(title_lines):
        draw.text((74, 630 + line_index * 24), line, font=title_font, fill=fg)
    draw.text((1206, 629), f"{index + 1:02d} / {len(plan.beats):02d}", anchor="ra", font=_font(20, True), fill=fg)
    if canvas.size != (plan.style.width, plan.style.height):
        canvas = canvas.resize((plan.style.width, plan.style.height), Image.Resampling.LANCZOS)
    canvas.save(destination)
    _icon(beat.visual_prompt, accent, icon_path)


@dataclass(frozen=True)
class NarrationAudio:
    path: Path
    spoken_duration: float
    visual_duration: float
    captions: CaptionTrack
    peak: float
    rms: float


def synthesize_voice(plan: LessonPlan, directory: Path) -> list[NarrationAudio]:
    from kokoro_onnx import Kokoro

    model_dir = Path(__file__).resolve().parents[2] / "data/models/kokoro"
    model = model_dir / "kokoro-v1.0.onnx"
    voices = model_dir / "voices-v1.0.bin"
    if not model.exists() or not voices.exists():
        raise RuntimeError("Kokoro model files are missing; run scripts/setup-education.sh")
    kokoro = Kokoro(str(model), str(voices))
    result = []
    for index, beat in enumerate(plan.beats):
        timings = []
        if hasattr(kokoro, "create_timed"):
            samples, rate, timings = kokoro.create_timed(beat.narration, voice=plan.voice, speed=1.0, lang="en-us")
        else:
            samples, rate = kokoro.create(beat.narration, voice=plan.voice, speed=1.0, lang="en-us")
        samples = np.asarray(samples, dtype=np.float32)
        if samples.ndim != 1 or not len(samples) or rate <= 0 or not np.isfinite(samples).all():
            raise RuntimeError(f"Narration for {beat.id} has invalid audio samples")
        peak, rms = float(np.max(np.abs(samples))), float(np.sqrt(np.mean(samples**2)))
        if peak > 1.0 or rms < 0.0001:
            raise RuntimeError(f"Narration for {beat.id} is clipped or silent")
        spoken = len(samples) / rate
        track = caption_cues(beat.narration, spoken, timings=timings,
                             phonemize=lambda text: kokoro.tokenizer.phonemize(text, lang="en-us"))
        wav = directory / f"voice-{index:02d}.wav"
        sf.write(wav, samples, rate)
        # Quantize the visual tail to the frame clock before encoding. Captions
        # always stop at the end of speech, not at the end of that tail.
        visual_duration = math.ceil((spoken + .45) * plan.style.fps) / plan.style.fps
        result.append(NarrationAudio(wav, spoken, visual_duration, track, peak, rms))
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
    result = run_captured(args, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])


def _srt_time(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _caption_block(index, start, end, text, *, webvtt=False):
    begin, finish = _srt_time(start), _srt_time(end)
    if webvtt:
        begin, finish = begin.replace(",", "."), finish.replace(",", ".")
        text = html.escape(text, quote=False)
    return f"{index}\n{begin} --> {finish}\n{text}\n"


def render_lesson(plan: LessonPlan, directory: Path, on_progress=None, diagram_client=None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    voices = synthesize_voice(plan, directory)
    clips, sources, subtitles, cursor, fallback_count, missing_assets = [], [], [], 0.0, 0, 0
    beat_reports, vtt_subtitles = [], []
    for index, (beat, narration) in enumerate(zip(plan.beats, voices)):
        voice, duration = narration.path, narration.visual_duration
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
        manim_source, fallback_reason, renderer_used = None, "", "local_card"
        if beat.layout != "summary":
            from .lesson_motion import render_layout
            try:
                manim_source = render_layout(beat, plan.style, duration, directory / "motion" / beat.id)
                renderer_used = "trusted_motion"
            except Exception:
                fallback_reason = "Reviewed motion layout failed validation; used an explanatory card."
        elif beat.renderer == "manim" and diagram_client is None:
            fallback_reason = "Diagram generation unavailable; used an explanatory card."
        elif beat.renderer == "manim" and not 2 <= duration <= 60:
            fallback_reason = "Narration falls outside the supported diagram duration."
        if beat.layout == "summary" and beat.renderer == "manim" and diagram_client is not None and 2 <= duration <= 60:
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
                    renderer_used = "generated_manim"
                else:
                    fallback_reason = "Diagram failed validation after bounded repair."
            except Exception:
                fallback_reason = "Diagram rendering failed; used an explanatory card."
        if (beat.renderer == "manim" or beat.layout != "summary") and manim_source is None:
            fallback_count += 1
        if manim_source:
            _run(["ffmpeg", "-y", "-v", "error", "-i", str(manim_source), "-i", str(voice),
                  "-map", "0:v:0", "-map", "1:a:0", "-af", "apad,aresample=48000",
                  "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                  "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", str(clip)])
            clips.append(clip)
            # Keep the same caption and timeline logic below.
        else:
            _render_card_clip(plan, beat, card, icon, voice, duration, clip)
            clips.append(clip)
        actual_duration = float(probe(clip)["format"]["duration"])
        if not math.isfinite(actual_duration) or actual_duration < narration.spoken_duration:
            raise RuntimeError("A visual clip truncated its approved narration")
        for cue in narration.captions.cues:
            subtitle_number = len(subtitles) + 1
            subtitles.append(_caption_block(subtitle_number, cursor + cue.start, cursor + cue.end, cue.display_text))
            vtt_subtitles.append(_caption_block(subtitle_number, cursor + cue.start, cursor + cue.end,
                                                cue.display_text, webvtt=True))
        beat_reports.append({
            "id": beat.id, "start": cursor, "duration": actual_duration,
            "narration_duration": narration.spoken_duration,
            "requested_renderer": beat.renderer, "actual_renderer": renderer_used,
            "fallback_reason": fallback_reason,
            "caption_method": narration.captions.method, "caption_reason": narration.captions.reason,
            "narration_peak": narration.peak, "narration_rms": narration.rms,
            "source_ids": list(beat.source_ids),
        })
        cursor += actual_duration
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
          "-filter_complex", f"[0:a]loudnorm=I={plan.style.audio_lufs}:TP=-1.5:LRA=11[voice];[1:a]volume=0.22,aresample=48000[bed];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
          "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(output)])
    srt = "\n".join(subtitles)
    (directory / "captions.srt").write_text(srt, encoding="utf-8")
    (directory / "captions.vtt").write_text("WEBVTT\n\n" + "\n".join(vtt_subtitles), encoding="utf-8")
    credits = [f"{plan.title}\nImage credits — keep these with published copies.\n"]
    for asset in sources:
        credits.append("\n".join((asset["title"], "Creator: " + asset["artist"], asset["url"],
                                  asset["license"] + " — " + asset["license_url"], asset["modifications"])))
    if not sources:
        credits.append("No third-party images were used. Visuals were created locally.")
    (directory / "credits.txt").write_text("\n\n".join(credits) + "\n", encoding="utf-8")
    references = ["Reference material for this video. Attached sources do not by themselves verify every claim."]
    references.extend(f"[{source.id}] {source.title}\n{source.url}\n{source.excerpt}" for source in plan.sources)
    if not plan.sources:
        references.append("No factual reference sources were attached. Review claims before publishing.")
    (directory / "references.txt").write_text("\n\n".join(references) + "\n", encoding="utf-8")
    output_info = probe(output)
    output_duration = float(output_info["format"]["duration"])
    if not any(stream.get("codec_type") == "audio" for stream in output_info["streams"]):
        raise RuntimeError("Final video is missing narration audio")
    if abs(output_duration - cursor) > max(.2, len(plan.beats) / plan.style.fps):
        raise RuntimeError("Final video duration does not match its measured narration timeline")
    from .cli import digest
    with output.open("rb") as video_stream:
        output_hash = hashlib.file_digest(video_stream, "sha256").hexdigest()
    (directory / "manifest.json").write_text(json.dumps({
        "kind": "education", "sources": sources, "llm_calls": getattr(diagram_client, "calls", 0),
        "manim_fallback_count": fallback_count, "asset_fallback_count": missing_assets, "metered_video_cost_usd": 0,
        "music": "procedurally generated instrumental", "voice": "Kokoro ONNX", "voice_id": plan.voice,
        "output": output_info, "beats": beat_reports, "mode": plan.mode,
        "references": [source.model_dump(mode="json") for source in plan.sources],
        "approved_plan_sha256": digest(plan), "sha256": output_hash,
    }, indent=2), encoding="utf-8")
    return output


def _render_card_clip(plan, beat, card, icon, voice, duration, clip):
        frames = math.ceil(duration * plan.style.fps)
        sx, sy = plan.style.width / 1280, plan.style.height / 720
        filters = (
            "[0:v]format=yuv420p[bg];"
            f"[1:v]format=rgba,scale={round(250*sx)}:{round(250*sy)},fade=t=in:st=0.5:d=0.4:alpha=1[fg];"
            f"[bg][fg]overlay=x='{802*sx}+{10*sx}*sin(t*2)':y='{225*sy}+{9*sy}*sin(t*1.4)':shortest=1[v]"
        ) if beat.visual == "cutout" else (
            "[0:v]split[layout][picture];"
            f"[picture]crop={round(556*sx)//2*2}:{round(438*sy)//2*2}:{round(650*sx)}:{round(132*sy)},"
            f"zoompan=z='min(zoom+0.0002,1.06)':d={frames}:"
            f"s={round(556*sx)//2*2}x{round(438*sy)//2*2}:fps={plan.style.fps}[moving];"
            f"[layout][moving]overlay={round(650*sx)}:{round(132*sy)}:shortest=1,format=yuv420p[v]"
        ) if beat.visual == "image" else (
            "[0:v]format=yuv420p[v]"
        )
        args = ["ffmpeg", "-y", "-v", "error", "-framerate", str(plan.style.fps), "-loop", "1", "-i", str(card)]
        if beat.visual == "cutout":
            args += ["-framerate", str(plan.style.fps), "-loop", "1", "-i", str(icon)]
        args += ["-i", str(voice), "-filter_complex", filters, "-map", "[v]", "-map", f"{2 if beat.visual == 'cutout' else 1}:a:0",
                 "-af", "apad,aresample=48000", "-t", f"{duration:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", str(clip)]
        _run(args)
