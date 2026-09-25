# Cinetra

[GitHub repository](https://github.com/Mohamed-Yossri/cinetra) · [Live studio](https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai)

An idea-to-video studio with **fun explainer** and **educational** modes on the existing website. Both share audience, depth, length and voice controls and the same rendering pipeline. Tone and explanation depth shape AI-written scripts; an authored script keeps its wording in either mode. Read [HANDOFF.md](HANDOFF.md) to continue development, [AGENTS.md](AGENTS.md) for repository instructions, and [the quality review](docs/quality-review.md) for researched component choices and acceptance criteria.

Code can be edited from a lightweight Windows checkout. Keep model files, inference, rendering and full tests on the existing Lightning machine with its NVIDIA L4. Kokoro currently runs there on CPU; no model is required on the user's Windows computer. English is supported; Arabic remains optional future work pending voice and layout validation.

## Current workflow

[Watch the narrated water-cycle demo](examples/cinetra-explainer-demo.mp4) · [Demo captions](examples/cinetra-explainer-demo.vtt). It demonstrates the three trusted layouts with simple labeled nodes and arrows.

1. Enter an idea or an exact narration script. Choose fun/educational tone, audience, depth, length and an English voice.
2. Review the script, visual routes, motion-layout labels, and available reference material. A bounded Wikipedia lookup attaches up to three excerpts; they are references to check, not a claim that every sentence is verified.
3. Approve that exact version-2 plan once, including its narration, visual choices, labels and references. Retries retain its original hash and timestamp. A stale review page cannot approve a newer edit.
4. Local Kokoro voice defines scene timing. Reviewed sequences, comparisons and cycles use trusted animated templates. Freeform diagrams use the capped Manim generator; images and cutouts use the existing licensed-media route.
5. Download MP4 or a package containing video, captions, full image credits, factual references and a manifest recording what actually rendered. Keep the image credits with published copies.

The original animation workflow and version-1 approvals remain compatible. No paid video adapter or new large model is installed.

## Website

Both video modes use `/studio/new/lesson/`. Target lengths are approximate drafting targets: about one minute, two to three minutes, or four to five minutes. Supplied narration is preserved, so its measured speaking time determines the final length. The older short animation workflow remains available at `/studio/new/` for existing projects. The app also includes email/password sign-up and sign-in, private projects, durable jobs, progress, retries, queued cancellation, deletion and password changes. It uses Django’s authentication/session/CSRF stack.

```bash
cd /teamspace/studios/this_studio
scripts/start-app.sh
```

Open port 8080 through Lightning’s Ports panel. The current studio endpoint is [Cinetra](https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai). Availability follows the studio’s running state. On a regular local machine visit `http://localhost:8080`; set `CINETRA_HTTPS=0` for HTTP. Do not launch a second app/worker if they are already running.

The web server and render worker are separate processes sharing `data/cinetra.sqlite3`. Queue entries survive restarts. Interrupted renders are marked failed and can be retried. A worker lock prevents simultaneous workers on this installation. Defaults: one active renderer, up to eight NIM attempts for selected Manim diagrams, five render reservations/user/day, twenty/studio/day, and at most three rendering attempts of one approved project. A separate planning ledger allows five AI drafts/user/day and twenty/studio/day, each with at most three attempts. Both ledgers survive project deletion; failed planning consumes its reservation. Authored scripts can still use local planning after the planning allowance is exhausted.

All web data is private to its account. Credentials, session state, generated files and logs live under ignored `data/`; nothing there should be pushed. Email verification and emailed password-reset links are not configured. Account password changes work; an administrator can use Django’s `changepassword` command for recovery.

```bash
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py createsuperuser
```

See [reuse research](docs/reuse-research.md) for the existing projects and components assessed before implementation.

## Educational pipeline

Authored wording and its order are preserved; whitespace is normalized when splitting beats. For an idea-only request, NIM drafts narration using the selected tone/depth and available reference excerpts. A second bounded request proposes a palette, music mood, visual route, source associations and reviewed labels. Sequences, comparisons and cycles render from trusted Manim templates without additional API calls. At most two freeform diagrams use the isolated generator and repair loop. Other beats use clean cards, licensed Wikimedia images with movement confined to the image area, and transparent pop-up objects. Failed diagrams become neutral explanatory cards instead of invented mechanisms. The manifest records the actual renderer, timing, fallback reason and references for each beat.

Install the Kokoro model files on a fresh machine before rendering lessons:

```bash
scripts/setup-education.sh
```

Model files stay in ignored `data/models/` on Lightning. English voice choices are Heart, Bella and Michael. Measured narration determines frame-quantized visual durations; measured encoded clip durations determine the joined timeline. Kokoro phoneme timing is used for phrase captions only when the full phoneme mapping matches exactly. Otherwise timing is explicitly marked `estimated_text_proportion` in the manifest. This is not independent word-level forced alignment. Audio checks reject non-finite, silent or clipped narration. Background music remains a locally generated procedural instrumental bed; arbitrary generated image cutouts and learned music models are optional future experiments.

To reproduce the included educational motion benchmark on Lightning without network or AI calls, review the printed plan, then run with `--approve` and a fresh output directory. The [quality review](docs/quality-review.md#executed-render-evidence) records the measured output and its limits.

```bash
.venv/bin/python scripts/render-benchmark.py --output data/benchmark
.venv/bin/python scripts/render-benchmark.py --output data/benchmark --approve
```

## Rendering engine

[Watch the original nine-second animation demo](examples/cinetra-demo.mp4).

The original animation compiler remains available: prompt → Manim code → isolated render → validation → bounded repair → template fallback. Revideo supplies a second deterministic motion template. FFmpeg normalizes and joins the clips. There are no metered video providers or Remotion dependencies.

## Use on this Lightning machine

```bash
cd /teamspace/studios/this_studio
source .venv/bin/activate
cinetra draft 'Animate a teal planet orbiting a white star' --title 'Gravity in motion' --job jobs/my-video
cinetra approve jobs/my-video
cinetra render jobs/my-video
```

`approve` displays the complete storyboard and asks once. Edit `storyboard.json` before approving if needed. Rendering verifies its hash, then runs unattended. Output is `jobs/my-video/output.mp4`. A changed storyboard requires renewed approval. `--yes` on `approve` is an explicit noninteractive approval for scripts.

For a two-backend film:

```bash
cinetra import examples/mixed.json --job jobs/mixed
cinetra approve jobs/mixed
cinetra render jobs/mixed
```

For no API requests, add `--template` to `draft` and `--offline` to `render`. Offline mode renders title templates; it does not interpret the visual prompt. Revideo currently supports only `mode: template` and uses the title in a fixed motion design.

## Cost and credentials

Default cost ceiling is $0 and paid video routes are not implemented. NIM uses your account's credits/quota; the API does not expose a reliable remaining-credit balance here. Lightning compute/storage may incur its own cost. No claim of unlimited free inference is made.

The client reads `NVIDIA_KEY` (your Lightning secret) or `NVIDIA_NIM_API_KEY`. Keys are never written into jobs or passed to renderers. Gemini and Hugging Face credentials are left unused. Defaults verified on this machine:

- Code: `nvidia/nemotron-3-super-120b-a12b`.
- Vision: `meta/llama-3.2-11b-vision-instruct`.
- Override with `CINETRA_CODEGEN_MODEL`, `CINETRA_VISION_MODEL`, and `NVIDIA_NIM_BASE_URL`.

Web drafting uses Nemotron 3's documented [non-reasoning request control](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-super-120b-a12b-infer) so its short request budget produces narration rather than spending the budget on reasoning. This setting applies only to planning on that model family; code generation and vision keep their existing configuration. Planning allows 30 seconds per request and a shared 45-second best-effort budget starting at the first model call, after reference lookup. Timeouts, provider limits, configuration failures and incomplete responses have distinct, safe error messages; raw provider responses are never displayed or logged by the web error handler.

The originally proposed Qwen endpoint returned HTTP 410 on September 25, 2026. The larger Llama vision endpoint timed out in our check; the 11B model successfully described a rendered frame.

Eight HTTP attempts per job by default (`render --max-calls 8`), including failed/retried calls. The shared in-process limiter spaces requests at 40/minute per model with two concurrent requests maximum, bounded exponential backoff, and no paid-provider failover. The limiter is in-process; the website has a single render worker. Running an independent CLI concurrently adds a separate limiter, so do not run both for live inference if the account quota is tight.

## Artifacts and guarantees

- Strict Pydantic scene/style contracts and the shared `render(scene_spec, style) -> Path` protocol.
- Per-attempt source, logs, three sampled frames, bounds findings, and per-scene reports. A report marks any fallback explicitly.
- By default, up to three generated Manim attempts, then a known-good title template for legacy scenes. Lessons use explanatory cards when their generated diagram cannot be used. LLM/network errors also lead toward these bounded fallbacks.
- A blank-frame heuristic at 20%, 50%, and 80%; object bounds checked during animation and at completion; duration, dimensions and FPS checks. Vision receives error context and a sampled image when a render exists. These are engineering checks, not a proof of semantic correctness or exhaustive visual QA.
- Generated code runs under Linux bubblewrap with no network, no credentials, read-only Python/system libraries and only its sandbox subdirectory writable, plus CPU/memory/file-size limits and a wall timeout. Parent logs and normalized outputs stay outside that directory. Artifact extraction rejects symlinks and oversized files; raw media probing and normalization use a fresh sandbox. The Manim path fails closed if isolation cannot start. Aggregate container/cgroup quotas remain necessary before public multi-tenant use.
- Resolution, FPS, aspect ratio, background and encoded output format are normalized. Fonts/palette are provided to generation and template defaults; generated code can still choose nonconforming styling. Font/color compliance is not yet a comprehensive validator.
- H.264/yuv420p output with 48kHz stereo AAC. Educational lessons include narration and music; legacy short animations are still silent. Audio and semantic QA should be reviewed by a person before publishing.

## Install and test

Python 3.11, Node 22+, FFmpeg, Cairo/Pango, fonts, bubblewrap and Chromium runtime libraries are required. `scripts/setup.sh` installs the tested Ubuntu/Lightning dependencies. Python packages and Node packages are locked. Revideo telemetry is disabled during rendering.

```bash
.venv/bin/pytest -q
.venv/bin/cinetra doctor
```

Tests exercise real Manim/FFmpeg and Kokoro renders, compile/blank/clipped failure paths, successful repair, hard fallback, approval invalidation, isolation, and API-call budgeting. They do not spend API credits.

## Scope and research

The website has a script-first planner, three trusted motion layouts and bounded reference lookup. Reference excerpts and model-proposed associations require human fact review; Wikimedia images may be illustrative rather than evidence for a claim. Image selection still occurs during rendering, so pre-approval asset previews and selection remain future work. The legacy CLI still wraps short animations. No paid video aggregator, Remotion, or photorealistic image generation is used. Hosting remains the existing Lightning studio.

Source patterns inspected before implementation:

- [short-video-maker](https://github.com/gyoridavid/short-video-maker), commit `9bb9a21`: `ShortCreator.ts` separates queue orchestration from injected media services.
- [content-machine](https://github.com/45ck/content-machine), commit `46cfe45`: `src/core/pipeline.ts` carries explicit script/audio/visuals/render stages and artifacts. Its current source already includes routing policies; the initial notes understated this prior art.
- [OpenReels](https://github.com/tsensei/OpenReels), commit `edc1c97`: provider abstraction and structured-output handling in `src/providers/llm/base.ts`.
- [Revideo rendering API](https://midrender.com/revideo/docs/api-reference/renderer/renderVideo): local headless rendering with project variables. Installed Revideo 0.11.0 packages declare MIT licensing.

No prior-art implementation code was copied. Claims about future Remotion licenses, Sora dates, universal provider credits and generative-video prices were not needed for this implementation and are not treated as verified facts.
