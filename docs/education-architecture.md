# Educational-video architecture

Cinetra compiles a topic or supplied script into a 16:9 narrated video. Its current website offers **fun explainer** and **educational** modes. They share audience, depth, target length, voice and rendering controls; the difference is the requested script tone. The supported output language is English. [README](../README.md) shows the current website, real video frames and the pipeline diagram.

## Boundaries and contracts

The Django app stores a `VideoJob` in SQLite. A topic can be drafted through the capped NVIDIA NIM client; a supplied script keeps its words and punctuation in order, with whitespace normalized as beats are formed. A bounded English Wikipedia lookup provides up to three excerpts for review. Excerpts and any AI-proposed source associations are **not** automated fact checks.

New jobs use `LessonPlan` schema version 4, including duration preferences; existing version-3 visual contracts remain supported. Each beat contains exact narration, an executable `VisualPlan`, its renderer, actions, visible labels and any image prompt or query. `StyleContract` carries resolution, frame rate, palette, font and audio target. The user sees the script and visual route before the **single approval gate**. `LessonPlan.approval_json()` hashes the full v4 plan; v1/v2/v3 hashes keep their legacy representation. Edits after approval require a new approval. Retry retains the original plan, hash and timestamp.

The website handles sign-up/sign-in with Django sessions and CSRF protection, enforces ownership on project views and downloads, and maintains planning/render quota ledgers. A planning worker saves outlines, connected narration sections, review and visual batches; see [scope and duration](narrative-planning.md) for the workflow and research. A separate render worker claims approved queued jobs under a process lock. The web and both workers run on the same Lightning Studio and share `data/cinetra.sqlite3`. A failed or interrupted render can be retried under the original approved plan.

## Timing and render order

1. **Voice first.** Kokoro ONNX synthesizes approved narration on CPU, beat by beat. Actual waveform duration plus a small tail is rounded to the 30 fps frame clock; the final v3/v4 scene adds a 1.5-second closing pause. New AI narration follows an outline chosen from audience and depth, with automatic duration or an approximate target/budget. It has an upper capacity limit but no minimum word count to fill. A separate planning worker saves section drafts, continuity review and visual batches; see [narrative planning](narrative-planning.md). The review shows an estimated runtime and warns when an authored script misses its selected target. Supplied or approved narration is never expanded or trimmed to fill time.
2. **Resolve the approved visual.** `visual_runtime.render_visual()` dispatches the beat's exact `VisualPlan.kind`. It does not rewrite the beat or choose a different visual because a renderer failed.
3. **Validate.** Required v3/v4 visuals must render and pass a central-region temporal-difference check. This catches static scene middles, not incorrect science, misleading imagery, text overlap or every bad frame. Trusted mathematical visuals are labeled illustrative.
4. **Compose.** FFmpeg joins visual clips, then mixes original PCM narration aligned to their measured starts with a local procedural instrumental bed. Normalized speech and music are both resampled to 48 kHz before mixing; an audio-duration guard rejects an incomplete final track. The final scene fades after narration. This avoids AAC concatenation padding and a mixed-rate FFmpeg filter flush that previously lost the last words. Actual encoded clip durations determine caption offsets. SRT/VTT timing uses verified Kokoro phrase mapping where possible and explicitly marks proportional estimates otherwise.
5. **Export.** The private bundle includes the MP4, captions, full image credits, reference notes and a manifest with actual renderer, fallback, stage timings, motion evidence and approved-plan hash. Private and public demo MP4 responses support HTTP byte ranges for seeking; private routes retain ownership checks.

## Visual routes

| Approved recipe | Implementation | Failure behavior |
| --- | --- | --- |
| Scatter, margin, classification, feature-space lift, explicit-value bars, orbit, wave | Trusted Manim recipes in [`concept_motion.py`](../src/cinetra/concept_motion.py) | A v3/v4 visual failure stops export. |
| Network, process, comparison, kinetic text | Trusted Revideo template in [`lesson_revideo.py`](../src/cinetra/lesson_revideo.py) | A v3/v4 visual failure stops export. |
| Licensed photograph or transparent asset | Bounded Wikimedia Commons retrieval, validation and full attribution; Revideo animates the asset | Missing or unsuitable required media stops export. A cutout requires real transparency. |
| Original illustrative still | Pinned local Z-Image-Turbo in a separate GPU environment, at most two per plan; Revideo moves/crops the still | Cache identity includes prompt, style and recipe version. It is labeled an AI illustration, never factual evidence. |
| Custom mathematical mechanism | NIM writes Manim code; bubblewrap renders it with no network or secrets; bounded validation/repair | Up to two attempts per scene, four scenes and eight HTTP calls per job. Essential v3/v4 failures stop export. |

The old short-animation CLI and version-1/version-2 educational jobs retain their compatibility behavior, including explicitly reported legacy fallbacks. New v3/v4 jobs do **not** substitute title cards or slides for failed required visuals. Revideo runs trusted parameterized code, not arbitrary generated browser code.

## Safety and cost controls

Generated Manim code is confined in bubblewrap. Its child directory is the only writable render area, and decoded media is inspected in a second sandbox. Time, output size, frame validity and artifact paths are bounded. This is engineering isolation, not a complete multi-tenant container/cgroup system.

There is no paid video API or paid failover. Trusted diagrams, local images, local narration, procedural music and FFmpeg produce the frames. NIM planning and custom-code calls consume scarce API credits and use explicit per-job/rate limits. Lightning GPU compute and model storage can still cost money. A website visit may wake the Studio through the auto-started public port.

The current quality limits are concrete: reference notes do not verify every factual claim; licensed images are staged and previewable before approval, while local illustrations are generated from approved prompts afterward; captions may use estimated timing; music is procedural; pronunciation and a full watch/listen review still matter. A retry with missing approved image files requires a new review instead of selecting replacement photographs. Arabic narration, right-to-left layout, learned music and generated transparent cutouts are not supported yet. See the [quality review](quality-review.md) and [handoff](../HANDOFF.md) for test evidence and continuation details.
