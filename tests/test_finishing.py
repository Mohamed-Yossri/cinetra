from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from cinetra.contracts import StyleContract
from cinetra.education_media import assemble_narration, compose_final
from cinetra.media import probe
from cinetra.process import run_captured


def test_final_mix_keeps_last_spoken_audio_and_finishes_after_it(tmp_path):
    rate = 24000
    voices = []
    for index, (duration, frequency) in enumerate(((3.7, 440), (3.9, 880))):
        path = tmp_path / f"voice-{index}.wav"
        samples = .15 * np.sin(2 * np.pi * frequency * np.arange(round(duration * rate)) / rate)
        sf.write(path, samples, rate)
        voices.append(SimpleNamespace(path=path))
    timeline = [{"start": 0, "duration": 4.2}, {"start": 4.2, "duration": 4.8}]
    speech = tmp_path / "speech.wav"
    assemble_narration(voices, timeline, speech)
    combined, _ = sf.read(speech)
    assert len(combined) == 9 * rate
    assert np.max(np.abs(combined[round(8.2 * rate):])) == 0
    clip, bed, output = [tmp_path / name for name in ("clip.mp4", "music.wav", "output.mp4")]
    sf.write(bed, np.zeros(9 * rate), rate)
    result = run_captured(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
        "color=c=blue:size=320x240:rate=12:duration=9", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)])
    assert result.returncode == 0
    compose_final(clip, speech, bed, output, StyleContract(width=320, height=240, fps=12), 9)
    info = probe(output)
    assert abs(float(next(s for s in info["streams"] if s["codec_type"] == "audio")["duration"]) - 9) < .1
    decoded = run_captured(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(output),
                            "-vn", "-ac", "1", "-ar", str(rate), str(tmp_path / "decoded.wav")])
    assert decoded.returncode == 0
    audio, _ = sf.read(tmp_path / "decoded.wav")
    ending = audio[round(7.3 * rate):round(8.0 * rate)]
    assert np.sqrt(np.mean(ending ** 2)) > .02
    peak = np.argmax(np.abs(np.fft.rfft(ending))) * rate / len(ending)
    assert abs(peak - 880) < 5
    assert np.sqrt(np.mean(audio[round(8.4 * rate):] ** 2)) < .005


def test_narration_assembly_refuses_to_shorten_speech(tmp_path):
    path = tmp_path / "voice.wav"
    sf.write(path, np.ones(24000) * .1, 24000)
    with pytest.raises(RuntimeError, match="truncate"):
        assemble_narration([SimpleNamespace(path=path)], [{"start": 0, "duration": .5}], tmp_path / "bad.wav")
