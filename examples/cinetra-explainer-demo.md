# Narrated water-cycle example

[Video](cinetra-explainer-demo.mp4) · [English captions](cinetra-explainer-demo.vtt)

Rendered on the existing Lightning machine on September 26, 2026, from the
reviewable plan in [`scripts/render-benchmark.py`](../scripts/render-benchmark.py).
That script includes the USGS reference links and paraphrased notes supporting
the narration.

- Duration: 39.621 seconds; 1280×720 H.264 video with narration and music.
- Visuals: trusted sequence, comparison and cycle templates.
- Voice: existing Kokoro Heart model. Music: local procedural instrumental bed.
- Zero LLM calls, image searches, visual fallbacks or new model downloads.
- Captions: estimated phrase timing for the first beat; validated native Kokoro
  phrase timing for the remaining two. These are not independent word alignment.

This example demonstrates the integrated narration, captions and motion path.
Its simple labeled diagrams do not establish richer illustration quality,
freeform scientific accuracy or performance on other topics. Sampled frames
were inspected; full listening and browser acceptance remain separate checks.

To reproduce, use the installed environment on Lightning, first review the
printed plan, then explicitly approve it with a fresh output directory:

```bash
.venv/bin/python scripts/render-benchmark.py --output data/benchmark-review
.venv/bin/python scripts/render-benchmark.py --output data/benchmark-review --approve
```
