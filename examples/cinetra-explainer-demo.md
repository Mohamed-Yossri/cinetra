# Narrated SVM example

[Watch the 90-second video](cinetra-explainer-demo.mp4) · [English captions](cinetra-explainer-demo.vtt) · [Image credits](cinetra-explainer-demo-credits.txt) · [Reference notes](cinetra-explainer-demo-references.txt)

This example was rendered on the existing Lightning L4 from the reviewable plan in [`scripts/render-visual-benchmark.py`](../scripts/render-visual-benchmark.py). The exact plan and illustration prompt are in that script; rendering makes no NIM requests.

- Output: **90.389 seconds**, 1280×720, 30 fps, H.264 video with Kokoro narration and procedural music.
- Six audio-timed scenes: one locally generated still moved by Revideo, four trusted Manim mechanism scenes, and one Revideo process scene.
- Zero visual fallbacks and zero metered video-API cost in the manifest. The still is an AI illustration, not training data or factual evidence.
- The pinned local Z-Image-Turbo recipe preserves meaningful object colors while using the approved background/accent theme. Captions use validated Kokoro phrase mapping for this sample; this is not independent word alignment.
- The attached scikit-learn notes support human review of the SVM explanation; their presence alone does not certify every claim or diagram.

To reproduce on the configured Lightning machine, first inspect the printed plan, then explicitly approve it with a fresh output directory:

```bash
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark --approve
```

The local illustration model is required for this specific benchmark. See [the architecture](../docs/education-architecture.md) for routes and limits.
