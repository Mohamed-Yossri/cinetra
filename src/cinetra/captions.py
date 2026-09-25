"""Readable captions without rewriting the approved narration.

Kokoro reports phoneme durations, not word alignment. Native phrase boundaries
are used only when independently phonemizing every caption reproduces the full
utterance and the complete reported phoneme stream. Context-sensitive mismatches
fall back to explicitly estimated timing for the entire utterance.
"""

from dataclasses import dataclass
import math
import re
import textwrap
from typing import Callable, Iterable, Literal, Protocol


class PhonemeTiming(Protocol):
    phoneme: str
    start: float
    end: float


@dataclass(frozen=True)
class CaptionCue:
    start: float
    end: float
    text: str
    start_char: int
    end_char: int
    display_text: str


@dataclass(frozen=True)
class CaptionTrack:
    cues: tuple[CaptionCue, ...]
    method: Literal["kokoro_verified_phrase", "estimated_text_proportion"]
    reason: str = ""


_ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "st.", "vs.",
    "etc.", "e.g.", "i.e.", "fig.", "no.", "approx.", "dept.", "inc.",
}


def _sentence_end(token: str) -> bool:
    token = token.rstrip("\"'\u201d\u2019)]}")
    if token.endswith(("!", "?")):
        return True
    if not token.endswith(".") or token.lower() in _ABBREVIATIONS:
        return False
    # Initials and dotted abbreviations (U.S., Ph.D.) stay with their context.
    return not re.fullmatch(r"[A-Za-z]\.|(?:[A-Za-z]{1,3}\.){2,}", token)


def _display(text: str, line_chars: int) -> str:
    return "\n".join(textwrap.wrap(
        " ".join(text.split()), width=line_chars, break_long_words=True,
        break_on_hyphens=False,
    ))


def _weight(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def _spans(text: str, duration: float, line_chars: int, max_lines: int,
           max_duration: float) -> list[tuple[int, int]]:
    # Split an exceptionally long unbroken token by characters so exports still
    # obey the line limit. Exact source offsets preserve its original spelling.
    capacity = line_chars * max_lines
    units = [
        (start, min(start + capacity, match.end()))
        for match in re.finditer(r"\S+", text)
        for start in range(match.start(), match.end(), capacity)
    ]
    total = _weight(text)
    result: list[tuple[int, int]] = []
    current = None
    for start, end in units:
        if current is not None:
            candidate = text[current[0]:end]
            too_long = len(_display(candidate, line_chars).splitlines()) > max_lines
            too_slow = duration * _weight(candidate) / total > max_duration
            if too_long or too_slow:
                result.append(current)
                current = None
        current = (current[0] if current is not None else start, end)
        if _sentence_end(text[start:end]):
            result.append(current)
            current = None
    if current is not None:
        result.append(current)
    return result


def _compact(phonemes: str) -> str:
    # Spaces have useful durations, but their quantity depends on chunk joining.
    # Every non-whitespace symbol, including stress and punctuation, must match.
    return "".join(phonemes.split())


def _native_intervals(text: str, spans: list[tuple[int, int]], duration: float,
                      timings: list[PhonemeTiming], phonemize: Callable[[str], str]
                      ) -> tuple[list[tuple[float, float]] | None, str]:
    previous_end = 0.0
    spoken = []
    for timing in timings:
        try:
            symbol, start, end = timing.phoneme, float(timing.start), float(timing.end)
            valid = (
                isinstance(symbol, str) and len(symbol) == 1
                and math.isfinite(start) and math.isfinite(end)
                and 0 <= start <= end <= duration + 1e-6
                and start >= previous_end
            )
        except (AttributeError, TypeError, ValueError):
            return None, "invalid_native_timings"
        if not valid:
            return None, "invalid_native_timings"
        previous_end = end
        if not symbol.isspace():
            spoken.append((symbol, start, min(duration, end)))
    try:
        full = _compact(phonemize(text))
        parts = [_compact(phonemize(text[start:end])) for start, end in spans]
    except Exception:
        return None, "phonemization_unavailable"
    if not full or "".join(symbol for symbol, _, _ in spoken) != full:
        return None, "phoneme_stream_mismatch"
    if any(not part for part in parts) or "".join(parts) != full:
        return None, "phrase_phoneme_mismatch"
    intervals, offset = [], 0
    for part in parts:
        start = spoken[offset][1]
        end = spoken[offset + len(part) - 1][2]
        if end <= start:
            return None, "empty_native_interval"
        intervals.append((start, end))
        offset += len(part)
    return intervals, ""


def caption_cues(text: str, audio_duration: float, *,
                 timings: Iterable[PhonemeTiming] | None = None,
                 phonemize: Callable[[str], str] | None = None,
                 line_chars: int = 42, max_lines: int = 2,
                 max_duration: float = 6.0) -> CaptionTrack:
    """Caption one unmodified utterance, with times relative to its audio.

    ``audio_duration`` excludes any visual tail. Pass the SAME phonemizer and
    language used for synthesis. ``cue.text`` is an exact source substring;
    ``display_text`` changes whitespace only to wrap captions. Character offsets
    retain the exact source relationship, even for unusual unbroken tokens.

    Native timing describes synthesis phrase boundaries, not independently
    verified word alignment. Without a complete match, all cue times are estimates
    weighted by non-whitespace characters. ``max_duration`` is a grouping target;
    a single very slowly spoken word can exceed it without changing the script.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Caption text must contain narration")
    if not math.isfinite(audio_duration) or audio_duration <= 0:
        raise ValueError("Audio duration must be positive and finite")
    if (not isinstance(line_chars, int) or isinstance(line_chars, bool) or line_chars < 1
            or not isinstance(max_lines, int) or isinstance(max_lines, bool) or max_lines < 1
            or not math.isfinite(max_duration) or max_duration <= 0):
        raise ValueError("Caption limits must be positive")
    spans = _spans(text, audio_duration, line_chars, max_lines, max_duration)
    native = list(timings) if timings is not None else []
    intervals, reason = None, "native_timing_unavailable"
    if native and phonemize is not None:
        intervals, reason = _native_intervals(text, spans, audio_duration, native, phonemize)
        # Real timings can expose a slower phrase than text estimates predicted.
        # Split such phrases on existing word boundaries and validate again.
        while intervals is not None:
            refined = []
            for (start, end), (begin, finish) in zip(spans, intervals):
                words = list(re.finditer(r"\S+", text[start:end]))
                if finish - begin > max_duration and len(words) > 1:
                    middle = len(words) // 2
                    refined.extend(((start, start + words[middle - 1].end()),
                                    (start + words[middle].start(), end)))
                else:
                    refined.append((start, end))
            if refined == spans:
                break
            spans = refined
            intervals, reason = _native_intervals(text, spans, audio_duration, native, phonemize)
    method = "kokoro_verified_phrase"
    if intervals is None:
        method = "estimated_text_proportion"
        total, consumed, intervals = _weight(text), 0, []
        for start, end in spans:
            begin = audio_duration * consumed / total
            consumed += _weight(text[start:end])
            intervals.append((begin, audio_duration * consumed / total))
    return CaptionTrack(
        cues=tuple(CaptionCue(begin, finish, text[start:end], start, end,
                              _display(text[start:end], line_chars))
                   for (start, end), (begin, finish) in zip(spans, intervals)),
        method=method, reason=reason,
    )
