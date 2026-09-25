# Educational-video architecture

The product is a **script-driven, audio-timed compiler** for 16:9 YouTube videos. The signed-off `LessonPlan` is the contract: narration, visual route, style, mood and $0 video-API ceiling. Changing it after approval invalidates the approval hash. The web worker serializes local renders and runs unattended after the one review gate.

## Current path

1. **Write/review.** A user supplies a script or requests a topic draft. NIM may generate a draft and one JSON visual plan. Authored wording stays in order. Density is accessible/balanced/detailed; target length is short/standard/deep for AI-written drafts. The editor shows the complete script and each route before approval.
2. **Voice defines time.** [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) synthesizes each beat locally on CPU. We measure resulting samples, add a small tail, and give the visual clip that exact duration. This avoids estimating speech timing from word count for the video itself.
3. **Visuals are routed.** Up to two diagram beats use the existing Manim codegen/vision repair sandbox when NIM is available. Image beats search Wikimedia Commons and accept only a short allowlist of public-domain/Creative Commons licenses, recording title, artist, license and URL. FFmpeg applies a subtle zoom to a composed image card. Cutout beats use licensed transparent PNGs when available, otherwise a locally drawn transparent illustration; both pop and float during narration. If a remote image or Manim render fails, a local illustration completes the beat and the fallback is counted.
4. **Sound and finish.** A rights-clear procedural instrumental pad is selected by mood, mixed underneath loudness-normalized narration, and limited. FFmpeg outputs 1280×720 H.264/AAC. SRT and VTT captions and an asset manifest are saved beside the MP4. Caption timing inside a beat is proportional to sentence length; it is not word-level forced alignment.

The design intentionally distinguishes **factual evidence** from **illustration**. A generated or retrieved image can explain a concept but should not be presented as a real photograph of a specific claimed event unless a reviewed source establishes that link. A human should check factual claims, pronunciation and visual interpretation before publishing.

## Why these parts

- We reused the existing Manim sandbox/repair loop rather than introducing arbitrary generated browser code into the new lesson path.
- [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Licensing) offers reusable media with license metadata. We store credits, do not treat search results as fact verification, and fall back to local artwork when a file is unsuitable.
- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) is Apache-2.0 and its ONNX wrapper runs on CPU, leaving the L4 free for later image work.
- [Z-Image-Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) is an Apache-2.0 local still-image candidate for this L4. It is **not installed or wired yet**. Add it as a sequential, cached still-image provider after testing actual GPU memory, download size, licensing and output quality; do not silently make it a required startup dependency.
- [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet) is an MIT-licensed segmentation candidate for removing backgrounds from generated object stills. It is **not installed or wired yet**. Avoid the default BRIA RMBG weights for unrestricted commercial use; their license is different.
- [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) is a candidate for richer instrumental music, behind a music-provider interface. It is **not installed or wired yet**. The current generated procedural bed guarantees an offline result and avoids the model download at startup.

## Next quality milestones, in order

1. **Factual grounding.** Accept source links, extract cited claims into the draft, attach those citations to beats, and expose a claim-review UI. Do not auto-cite a photo search result as support for a narration claim.
2. **Visual semantics.** Add a local image provider for non-factual concept illustrations, then segment selected objects to transparent PNGs; cache assets by prompt/model/version. Route diagrams to Manim only when spatial/quantitative accuracy can be checked. Add an image/diagram preview before approval once cached previews are practical.
3. **Audio polish.** Add pronunciation overrides, voice choice, pause controls and voice QA. Replace sentence-proportional captions with forced alignment. Generate musical phrases with a model if it proves better than the procedural bed; duck music around speech and compare loudness across completed exports.
4. **Editorial pacing.** Support beat-level timing adjustments, visual refresh within long narration beats, chapter cards, source cards, and transition styles. Keep all timings driven by measured narration. Add automated checks for black/clipped frames, missing source credits, silent audio, long static stretches and text contrast.
5. **Operational scale.** Cache repeated assets, put models in separate workers, add resource budgets per job, and strengthen multi-tenant isolation before public launch. Paid video generation remains absent unless a later product decision explicitly enables it.
