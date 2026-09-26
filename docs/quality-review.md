# Cinetra quality and component review

Updated September 26, 2026, including the visual-pipeline failure follow-up. This
review distinguishes the earlier layout demonstration, subsequently verified
components, and full-video acceptance still in progress. Read `HANDOFF.md` for
the latest deployment and aggregate test results.

## Product decisions

- Support educational explanations and fun explainers on the existing website,
  with shared audience, depth, length and voice controls. Mode changes the tone
  and structure of AI-written narration; depth changes its level of explanation.
  Supplied wording stays intact. Humor must not turn invented information into
  cited fact.
- English is the primary supported narration language. Arabic remains optional
  future work requiring a suitable voice, pronunciation evaluation, caption
  alignment and right-to-left layout checks. A multilingual model label alone is
  insufficient evidence of Arabic support.
- Produce 16:9 videos with selectable audience/depth and three approximate target
  lengths. Preserve an authored script; measure the resulting audio rather than
  forcing it to fit a requested duration by deleting or rewriting narration.
- Keep exactly one storyboard approval. The approved narration and visual route
  remain immutable during repair, rendering and retry. Quality checks after
  approval run unattended; they are not another approval gate.
- Keep the video-API cost ceiling at $0 and NIM attempts capped. A permissive
  model license does not provide free GPU time, storage or unlimited inference.
  Heavy model installation and execution stay on Lightning. No paid image/video
  provider is used by the implementation described here.

## Keep the existing foundation

Django authentication, a durable single-worker queue, CPU narration, deterministic
FFmpeg composition, trusted templates and isolated Manim are appropriate for one
Lightning studio. The inspected remote GPU is an NVIDIA L4 with 23,034 MiB total
memory. The measured Z-Image run below establishes one still-image configuration;
it does not establish performance for untested image or music models.
Model files, inference and heavy tests stay on this machine; the user's Windows
checkout needs no local models.

The main problems are editorial and operational: factual support, image relevance,
audio/caption quality, approval integrity, bounded API usage and reliable recovery.
A new frontend framework, distributed queue or general agent framework would not
resolve those problems by itself.

## Component decisions and evidence

| Component | Decision | Evidence and practical limits |
| --- | --- | --- |
| Kokoro ONNX narration | Keep the three English voice choices; improve pronunciation before changing providers. | The [Kokoro model](https://huggingface.co/hexgrad/Kokoro-82M) is Apache-2.0; the [ONNX wrapper](https://github.com/thewh1teagle/kokoro-onnx) is MIT. Its [voice guide](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) lists no Arabic voice and warns about weak very short utterances and rushing with long inputs. |
| Kokoro native timing | Use conservatively for readable phrase captions. | The installed remote wrapper exposes `create_timed`, and its installed model outputs are `waveform` and `duration`. Upstream [release notes](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) describe these duration exports. A filename alone would not have established that capability because release assets have changed. |
| Qwen3-ForcedAligner-0.6B | Optional comparison if native phrase timing is insufficient. | The [official model](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B) is Apache-2.0 and directly aligns supplied text and audio. Its 11 languages include English, but not Arabic, and inputs are limited to five minutes. L4 runtime, memory and scientific-term accuracy are unmeasured here. |
| WhisperX | Reasonable alternative benchmark; not required for the current single narrator. | [Upstream](https://github.com/m-bain/whisperX) uses BSD-2-Clause licensing and language-specific alignment models. It documents cases such as numerals/currency that cannot be aligned by a model's dictionary. Audit the selected model's terms separately; do not install speaker diarization for a known single voice. |
| stable-ts | Do not choose as the new default. | Its [README](https://github.com/jianfch/stable-ts) explicitly states that development is indefinitely paused. Convenient alignment APIs do not remove this maintenance issue. |
| Reference lookup | Current: one bounded Wikipedia request for up to three ranked excerpts and links. | [MediaWiki search](https://www.mediawiki.org/wiki/API:Search) and [TextExtracts](https://www.mediawiki.org/wiki/Extension:TextExtracts#API) support the fixed-endpoint lookup. Excerpts are review material, not independent validation or comprehensive primary-source research. The TextExtracts maintenance status argues for keeping this adapter small and replaceable. |
| General source extraction | Deferred until specific source types require it. | [Trafilatura](https://github.com/adbar/trafilatura) extracts text and metadata; versions from 1.8 use Apache-2.0. It is not part of the current Cinetra pipeline. Prefer an application-controlled, bounded fetch followed by extraction from supplied HTML over an unrestricted crawler. |
| Wikimedia Commons | Corrected and verified with an actual NASA photograph; asset previews and cross-run licensed-media caching remain separate work. | The live Imageinfo endpoint now returns `thumb.wikimedia.org` thumbnails, which the previous allowlist rejected. The repaired route accepts that exact host, checks raster thumbnail MIME, and preserves full attribution. [Imageinfo documentation](https://www.mediawiki.org/wiki/API:Imageinfo) describes `thumbmime` and thumbnail URLs. [Commons reuse guidance](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) provides no license warranty; [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) requires attribution, license reference and modification disclosure. A matching license does not establish relevance. |
| Z-Image-Turbo | Installed on Lightning and verified with one real concept illustration; use at most two generated illustrations per version-3 video. | The [official model](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) is Apache-2.0, with 6B parameters. The [Diffusers 0.36.0 API](https://huggingface.co/docs/diffusers/v0.36.0/en/api/pipelines/z_image) supports the pinned runtime; the [official example](https://github.com/Tongyi-MAI/Z-Image) supplies the nine-step, zero-guidance Turbo configuration and CPU-offload option. Measured L4 results below replace extrapolation from H800 claims. Output is labeled illustrative, not evidence. |
| BiRefNet | Not installed; background removal remains an optional future stage. | The [model](https://huggingface.co/ZhengPeng7/BiRefNet) is MIT. [Upstream measurements](https://github.com/ZhengPeng7/BiRefNet) report approximately 3.5GB FP16/BF16 inference memory, with speed figures from other GPUs. Pin reviewed code and model revisions, including any custom loading code, before considering installation. |
| BRIA RMBG-2.0 | Exclude from the unrestricted commercial default. | The [model card](https://huggingface.co/briaai/RMBG-2.0) restricts the published weights to noncommercial use; commercial use requires a separate agreement. Sharing the BiRefNet architecture does not transfer its license to these weights. |
| Procedural music | Keep as the current instrumental bed; prioritize level control and speech clarity. | It has no downloaded model or stock-track dependency. Output quality must be judged by listening; a generated pad is not equivalent to an arranged soundtrack. |
| ACE-Step 1.5 | Optional later benchmark for instrumental music. | The [published model](https://huggingface.co/ACE-Step/Ace-Step1.5) is MIT. Its [hardware guide](https://github.com/ace-step/ACE-Step-1.5/blob/main/docs/en/GPU_COMPATIBILITY.md) distinguishes 20–24GB from ≥24GB tiers, listing eight- versus ten-minute duration limits. Treat this studio as the smaller tier unless actual free memory and the exact configuration prove otherwise. Published A100/3090 speed claims are not L4 results. |

## What native caption timing establishes

Kokoro's timings describe individual phonemes produced during synthesis. They do
not independently verify that a name was pronounced correctly or that every
intended concept was spoken correctly.

`src/cinetra/captions.py` preserves narration using source character offsets and
creates readable phrase cues. It uses native boundaries only when all of these
conditions hold:

1. Timing values are finite, monotonic and within the measured narration audio.
2. The complete non-whitespace native phoneme stream matches phonemization of the
   complete approved narration.
3. Concatenated phonemes of every proposed cue also match that complete stream.

Context-dependent differences cause the entire beat to use explicit
`estimated_text_proportion` timing. Valid native output is labeled
`kokoro_verified_phrase`; neither method is described as independently validated
word alignment. Caption text keeps punctuation and spelling. Display wrapping
only changes whitespace. The visual tail is excluded from narration duration.

Read-only inspection with the installed phonemizer found matching cue mappings
for orbit, photosynthesis and motion samples; a sample containing abbreviations
and decimals correctly took the estimation path. Those checks used synthetic
timestamps over the real phoneme stream and are not an audio quality benchmark.
Those probes are separate from the executed render below. Final aggregate tests
and deployment status are recorded in `HANDOFF.md` after execution.

## Executed render evidence

### Historical layout-only benchmark

The earlier source-noted water-cycle benchmark produced a **39.621-second MP4** on the
Lightning machine, using all three trusted layouts: sequence, comparison and
cycle. The run used **zero LLM calls and zero visual fallbacks**. It used the
existing Kokoro voice model and procedural music, without image search or new
model downloads. Reproduce its reviewed plan with `scripts/render-benchmark.py`.
The previous deployment served that output through `/demo.mp4` and `/demo.vtt`.
The committed example and public demo routes now serve the later SVM benchmark;
the old water-cycle render remains reproducible through the script. This is
historical evidence for the three-layout path, not proof that arbitrary topics
receive useful visuals.

Sampled frames from all three layouts were visually inspected: labels were
legible, with no clipped labels in those frames. The style is simple labeled
nodes and arrows; this run does not demonstrate rich illustration.

This establishes that the narrated layout pipeline renders together. It does
not measure image-search relevance, freeform diagram accuracy, every voice or
topic, or the image/music models discussed elsewhere. Duration is the exported video's
length, not rendering latency. No full listen-through or new browser QA was
performed for this review. Those checks and broader visual review remain
separate acceptance work; final suite results are recorded in `HANDOFF.md`.

### Why the user's SVM video became a slideshow

The reported SVM job finished with **all 11 beats recorded as `local_card`**.
Its two generated Manim attempts failed and its four image attempts failed; the
other routes also ended in cards. The renderer produced narration and a valid
MP4, but that did not establish a useful explanatory video. The old water-cycle
sample and successful planning request did not cover this failure.

The follow-up introduces a version-3 executable visual plan. Each approved beat
includes its renderer, visual recipe, reviewed labels/data, asset query or image
prompt, and intended actions. Version-1 and version-2 hashes remain compatible;
an old approved video must not silently acquire a new storyboard. The trusted
Manim recipes cover illustrative scatter plots, feature-space transforms, bars,
orbits and waves. Revideo handles networks, processes, comparisons, kinetic text,
photographs, illustrations and genuine transparent assets. Custom generated
Manim remains bounded and isolated. These are specific implemented recipes,
not a general-purpose scientific animator.

A second renderer defect was found during the follow-up: the Revideo WASM
exporter encoded a 12-FPS render as 30 FPS, shortening its raw timeline. Later
normalization could hide the short clip by holding its last frame. The exporter
now receives the actual frame rate, and raw duration/frame-rate validation
rejects an incorrect timeline before normalization.

Component verification covered **five trusted Manim recipes** with 2.5-second
outputs and **six Revideo scene types** with 10-second outputs. Their recorded
sampled-motion checks passed **3/3 and 13/13 frame pairs**, respectively. This establishes changing frames in those samples;
it is not proof of mathematical correctness, meaningful motion throughout every
future scene, or a complete user-video acceptance pass. At this update, the new
full SVM and mixed-renderer benchmarks were still being rendered and reviewed;
their success was not claimed at that point. The later approved six-scene SVM
benchmark completed at **90.389 seconds**, 1280×720/30 fps, using one Revideo
illustration, four Manim mechanisms and one Revideo process, with zero visual
fallbacks and no NIM calls. Sampled frames are legible. The committed
[MP4](../examples/cinetra-explainer-demo.mp4),
[captions](../examples/cinetra-explainer-demo.vtt),
[credits](../examples/cinetra-explainer-demo-credits.txt) and
[reference notes](../examples/cinetra-explainer-demo-references.txt) now match
that run. This still does not substitute for full listening or factual review.

### Real licensed-image retrieval

The repaired Commons path retrieved **`File:The Earth seen from Apollo 17.jpg`**
on its first candidate, with its public-domain metadata, full NASA/Apollo 17
credit, source page and SHA256. The file was staged on Lightning for the Revideo
image benchmark. The lookup now limits queries to concise subject words, tries
at most two searches and eight candidates, continues after individual candidate
errors, bounds bytes/pixels, and allows SVG artwork only through the API's
verified raster thumbnail. SVG source is never executed.

Title/description checks reject unrelated branding, flags, symbols and document
scans, but lexical relevance is still a heuristic. Real transparent-cutout
searches were unreliable: some found no usable alpha image and generic queries
surfaced unrelated symbols. Those candidates were rejected. Existing transparent
rasters can be animated; arbitrary object extraction is not a verified feature.
Neither BiRefNet nor another background-removal model is installed.

### Real local illustration generation

Z-Image-Turbo is now installed in Lightning's ignored
`data/illustration-env` and `data/models/z-image-turbo`. The environment occupies
about **6.8 GiB** and model files about **31 GiB**. The application virtualenv was
left unchanged. No model files or inference moved to the user's Windows device.
`scripts/setup-illustrations.sh` installs the isolated runtime; its model snapshot
is pinned to **`f332072aa78be7aecdf3ee76d5c247082da564a6`**. The model's
[pinned card](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo/blob/f332072aa78be7aecdf3ee76d5c247082da564a6/README.md)
records Apache-2.0 terms; that model license is not presented as a blanket license
or factual guarantee for every generated output.

The verified package pins are Torch **2.8.0+cu128**, Diffusers **0.36.0**,
Transformers **4.57.6**, Accelerate **1.12.0**, Safetensors **0.7.0**,
Hugging Face Hub **0.36.0**, Pillow **12.1.0** and SentencePiece **0.2.1**.
The CUDA wheel choice follows the [official PyTorch release instructions](https://pytorch.org/get-started/previous-versions/).
Only standard installed pipeline/model classes and Safetensors are loaded;
downloaded configurations contain no custom-code mapping. Runtime loading is
local-only with a scrubbed environment and no `trust_remote_code` option.

One real generation produced a **512 x 512 PNG** depicting a small robot behind
two trays of geometric objects. The image was visually inspected: the subject
was recognizable, its white/teal/dark palette matched the video style, and it had
no unwanted text or logos. The recipe uses BF16, model CPU offload, seed 42,
nine steps and zero guidance. That first recipe then mapped the output to the
approved palette. This is conceptual artwork, not a diagram that proves classification.

| Measurement | Executed result |
| --- | --- |
| Pipeline/model load | 40.359 seconds |
| Generation | 60.918 seconds |
| Entire provider call, including imports/validation | 118.572 seconds |
| Peak Torch-reserved GPU memory | 12,468 MiB |
| Sampled `nvidia-smi` memory during generation | 12,708 MiB; not an exhaustive peak measurement |
| Exact cached retry | 0.019 seconds, identical image SHA256 |
| GPU allocation after worker exit | 0 MiB reported by `nvidia-smi` |

The validated image hash is
`0aee1032959cac78c50fa260a80c08dcda921eef41c20992bf3b4e3a941e861f`.
The generator's **11 focused tests** passed with fake inference, covering pinned
readiness, cache integrity, changed-palette invalidation, environment isolation,
invalid requests, blank output and explicit failures. The real call and cached
retry above are separate from those unit tests. No NIM or paid provider was used.

The first recipe's palette mapping made distinct objects too similar in a later
fruit scene. Recipe v2 now preserves meaningful generated colors while prompting
the approved background and accent. Its cache key changed, and a fresh SVM
illustration retained orange fruit against the navy theme in the final export.

The worker exits to release VRAM; each uncached subject currently incurs model
loading again. The measured cache retry is not a warm uncached generation
benchmark, and one inspected image does not establish reliable subject accuracy
across all topics. Generation errors remain explicit. Generated scenes disclose
their illustrative origin; transparent generation is unavailable. The integrated
SVM benchmark checks timing and composition on one topic; broader visual and
narration quality work remains.

## Evidence and illustrations are different records

A reference attached to a beat is material for review, not a certification that
every sentence is true. Keep source title, URL, excerpt and stable ID with the
draft. Validate every beat's reference ID against that source set. Show missing
coverage honestly. A source-search failure must not produce invented citations or
an unsupported "verified" label.

Keep illustration provenance separate: original asset page, full creator credit,
license reference, changes made and cached content hash. A generated illustration
cannot serve as factual evidence. Facts, especially dates, quantities, causal
claims and diagrams, need a source that actually supports them.

Future arbitrary URL ingestion needs bounded response sizes/timeouts, restricted
schemes, checks against private/local destinations and redirect revalidation.
Extracted page content is untrusted input, never agent instructions. A small
reference set does not require a vector database.

## Acceptance criteria

These criteria define a reviewable release. They are not assertions that all
items have passed, and they do not promise error-free automated filmmaking.

### Baseline work in this review

- Planning failures and scarce-credit exhaustion have clear user-facing outcomes.
  Supplied narration survives planning unchanged; unsupported topic drafting does
  not masquerade as researched content.
- Educational/fun mode, audience, supported voice and valid references participate
  in the approval contract. Old approved jobs remain compatible with their prior
  contract representation.
- Owner checks apply to every job view, artifact and mutation. Duplicate planning,
  approval and retry requests cannot bypass quotas or create duplicate work.
- Cancellation, deletion and worker recovery leave consistent durable state.
  A terminated worker cannot continue charging attempts through orphan processes.
- Caption exports preserve approved text, report their timing method, remain
  inside the audio timeline and never claim native accuracy after failed mapping.
- Missing media and Manim fallback remain visible in the output manifest. Full
  attribution accompanies the export package and is retained with published
  copies; private runtime data stays uncommitted.

### Representative video checks still required

Evaluate a bounded sample set without repeatedly spending NIM credits: a scripted
science explanation, a historical/factual explainer, a fun explainer, narration
with names/abbreviations/decimals, and a long supplied script. Reuse local cached
assets and trusted templates where the test does not concern generation.

- Inspect the actual 16:9 MP4 from beginning to end, including every transition.
  Check text clipping/overlap, contrast, wrong or misleading imagery, empty frames
  and long visually unchanged passages. Sampling a few frames is insufficient to
  claim complete visual quality.
- Listen to narration alone and the final mix. Check missing words, unusual
  pronunciation, truncated endings, clipping, distracting music and inconsistent
  loudness. Silence checks do not establish intelligibility.
- Check captions at the beginning, middle and end and around numbers and names.
  The intended default is at most two lines of 42 characters. Six seconds is a
  cue-grouping target, not a guarantee for an exceptionally slowly spoken word.
- Report actual duration. If an authored script exceeds the requested target,
  explain the mismatch before approval; never silently rewrite it afterward.
- Verify that a retry retains the approved script, routes and labels. Generated
  illustrations cache exact image bytes by subject, palette, model and recipe.
  Cross-run licensed-image caching remains planned; retries may select a different
  Commons asset for the same approved search route. Exercise corrupt, unavailable and
  disallowed media paths without paid failover or removal of the Manim sandbox.
- A reviewer can trace a factual claim to supporting source material and recover
  every required media credit from the delivered artifacts.

### Deferred experiments

For additional image, cutout or music models beyond the measured Z-Image setup,
record the exact
revision/license, total download and disk usage, load time, peak CPU RAM/VRAM,
cold/warm latency, output settings, failure behavior and representative output
quality on this L4. Run GPU-heavy stages sequentially, with explicit duration and
retry bounds and cached artifacts. Account for offload costs and dependency
conflicts. Keep the current pipeline usable when optional models are absent.

Arabic support additionally needs a voice whose documented language coverage
matches the intended dialect, evaluated pronunciation and normalization of names
and numbers, suitable alignment, bidirectional captions and right-to-left design
review. English ASR support or an Arabic interface translation does not meet that
acceptance criterion.

The initial component research used no large model downloads or live inference.
The subsequent Z-Image installation and real generation are explicitly recorded
above. Final integrated checks and deployment state belong in `HANDOFF.md`.
