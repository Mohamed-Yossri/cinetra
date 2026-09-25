from dataclasses import dataclass
import math

import pytest

from cinetra.captions import caption_cues


@dataclass
class Timing:
    phoneme: str
    start: float
    end: float


def native(text, step=0.1, initial=0.2):
    """A fake phonemizer with a deliberately transparent exact mapping."""
    return [Timing(char, initial + i * step, initial + (i + 1) * step)
            for i, char in enumerate(text)]


def assert_preserved(track, text):
    assert "".join(cue.text.replace(" ", "").replace("\n", "").replace("\t", "")
                   for cue in track.cues) == "".join(text.split())
    for cue in track.cues:
        assert cue.text == text[cue.start_char:cue.end_char]
        assert "".join(cue.display_text.split()) == "".join(cue.text.split())


def test_native_phrase_boundaries_follow_actual_phonemes_and_keep_exact_text():
    text = "Gravity bends paths.  Motion continues!"
    stamps = native(text)
    track = caption_cues(text, stamps[-1].end + 0.2, timings=stamps, phonemize=lambda s: s)
    assert track.method == "kokoro_verified_phrase"
    assert track.reason == ""
    assert len(track.cues) == 2
    assert track.cues[0].start == pytest.approx(0.2)
    assert track.cues[0].end == pytest.approx(stamps[text.index(".")].end)
    assert track.cues[1].start == pytest.approx(stamps[text.index("Motion")].start)
    assert_preserved(track, text)


def test_contextual_phoneme_change_falls_back_for_entire_utterance():
    text = "We read it. Then leave."
    def phonemize(value):
        return value if value == text else value.replace("read", "reed")
    track = caption_cues(text, 4, timings=native(text), phonemize=phonemize)
    assert track.method == "estimated_text_proportion"
    assert track.reason == "phrase_phoneme_mismatch"
    assert track.cues[0].start == 0
    assert track.cues[-1].end == 4
    assert_preserved(track, text)


def test_native_stream_must_cover_complete_utterance():
    text = "Every word must survive."
    track = caption_cues(text, 5, timings=native(text[:-1]), phonemize=lambda s: s)
    assert track.method == "estimated_text_proportion"
    assert track.reason == "phoneme_stream_mismatch"


@pytest.mark.parametrize("bad", [
    Timing("a", math.nan, 1), Timing("a", 0, math.inf), Timing("a", -0.1, 0.5),
    Timing("a", 1, 0.5), Timing("a", 0, 4), Timing("ab", 0, 1),
])
def test_invalid_native_times_never_escape_into_captions(bad):
    track = caption_cues("a", 3, timings=[bad], phonemize=lambda s: s)
    assert track.method == "estimated_text_proportion"
    assert track.reason == "invalid_native_timings"
    assert track.cues[0].start == 0 and track.cues[0].end == 3


def test_overlapping_native_times_are_rejected():
    track = caption_cues("ab", 3, timings=[Timing("a", 0, 1), Timing("b", 0.8, 2)],
                         phonemize=lambda s: s)
    assert track.reason == "invalid_native_timings"


def test_zero_length_native_phrase_is_rejected():
    track = caption_cues("a", 1, timings=[Timing("a", 0, 0)], phonemize=lambda s: s)
    assert track.reason == "empty_native_interval"


def test_no_model_still_produces_bounded_readable_monotonic_estimates():
    text = ("A planet moves forward while gravity pulls it inward, "
            "and the combination continuously changes the direction of its motion. ") * 3
    track = caption_cues(text, 42)
    assert track.method == "estimated_text_proportion"
    assert track.reason == "native_timing_unavailable"
    assert track.cues[0].start == 0 and track.cues[-1].end == 42
    assert all(0 < cue.end - cue.start <= 6 for cue in track.cues)
    assert all(left.end == right.start for left, right in zip(track.cues, track.cues[1:]))
    assert all(len(cue.display_text.splitlines()) <= 2 for cue in track.cues)
    assert all(len(line) <= 42 for cue in track.cues for line in cue.display_text.splitlines())
    assert_preserved(track, text)


def test_abbreviations_decimals_currency_and_punctuation_remain_intact():
    text = 'Dr. Smith used 3.14, not 3. "Why?" The U.S. figure was $13.60 in 2014.'
    track = caption_cues(text, 12)
    assert track.cues[0].text.startswith("Dr. Smith")
    assert any("U.S. figure" in cue.text for cue in track.cues)
    assert any("3.14" in cue.text for cue in track.cues)
    assert any("$13.60" in cue.text for cue in track.cues)
    assert_preserved(track, text)


def test_long_unbroken_tokens_wrap_without_loss():
    text = "x" * 180
    track = caption_cues(text, 9)
    assert len(track.cues) == 3
    assert all(len(cue.display_text.splitlines()) <= 2 for cue in track.cues)
    assert_preserved(track, text)


def test_slow_native_phrase_is_split_and_mapping_revalidated():
    text = "one two three four five six"
    # Text estimates group "one two" together, but these first seven phonemes
    # actually take four seconds. Native durations must trigger another split.
    edges = [i * 4 / 7 if i <= 7 else 4 + (i - 7) * 4 / (len(text) - 7)
             for i in range(len(text) + 1)]
    stamps = [Timing(char, edges[i], edges[i + 1]) for i, char in enumerate(text)]
    track = caption_cues(text, 8, timings=stamps, phonemize=lambda s: s, max_duration=3)
    assert track.method == "kokoro_verified_phrase"
    assert track.cues[0].text == "one"
    assert track.cues[1].text == "two"
    assert all(cue.end - cue.start <= 3 for cue in track.cues)
    assert_preserved(track, text)


def test_phonemizer_failure_is_explicit_estimation():
    def unavailable(text):
        raise RuntimeError("phonemizer unavailable")
    track = caption_cues("Example", 2, timings=native("Example"), phonemize=unavailable)
    assert track.reason == "phonemization_unavailable"
    assert track.method == "estimated_text_proportion"


@pytest.mark.parametrize("duration", [0, -1, math.nan, math.inf])
def test_duration_requires_finite_positive_audio(duration):
    with pytest.raises(ValueError):
        caption_cues("Example", duration)


def test_empty_script_is_rejected():
    with pytest.raises(ValueError):
        caption_cues(" \n ", 3)
