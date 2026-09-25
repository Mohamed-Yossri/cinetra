# Cinetra

[GitHub repository](https://github.com/Mohamed-Yossri/cinetra) · [Live studio](https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai)

A script-first educational video studio. Read [HANDOFF.md](HANDOFF.md) to continue development, [AGENTS.md](AGENTS.md) for repository instructions, and [the education architecture](docs/education-architecture.md) for the pipeline and next quality milestones.

## Website

The main flow creates narrated educational videos from a topic or supplied script. Users choose explanation depth and target length, review/edit the exact narration and visual choices, then approve once. Finished lessons have voiceover, gentle image movement, diagrams, pop-up illustrations, instrumental background music, downloadable captions, image credits and an MP4. The older short animation workflow remains available at `/studio/new/` for existing projects. The app also includes email/password sign-up and sign-in, private projects, durable jobs, progress, retries, queued cancellation, deletion and password changes. It uses Django’s authentication/session/CSRF stack.

```bash
cd /teamspace/studios/this_studio
scripts/start-app.sh
```

Open port 8080 through Lightning’s Ports panel. The current studio endpoint is [Cinetra](https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai). Availability follows the studio’s running state. On a regular local machine visit `http://localhost:8080`; set `CINETRA_HTTPS=0` for HTTP. Do not launch a second app/worker if they are already running.

The web server and render worker are separate processes sharing `data/cinetra.sqlite3`. Queue entries survive restarts. Interrupted renders are marked failed and can be retried. A worker lock prevents simultaneous workers on this local installation. Defaults: one active renderer, up to eight NIM attempts for selected Manim lesson diagrams, five render reservations/user/day, twenty/studio/day, and at most three rendering attempts of one approved project. The quota ledger survives project deletion.

All web data is private to its account. Credentials, session state, generated files and logs live under ignored `data/`; nothing there should be pushed. Email verification and emailed password-reset links are not configured. Account password changes work; an administrator can use Django’s `changepassword` command for recovery.

```bash
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py createsuperuser
```

See [reuse research](docs/reuse-research.md) for the existing projects and components assessed before implementation.

## Educational pipeline

An authored script is preserved. For a topic-only request, NIM drafts a script. A second bounded planning request proposes a subject-appropriate palette, music mood and visual route per spoken beat. The review page displays those choices before approval; the approval hash covers the complete plan. After approval, Kokoro ONNX synthesizes each beat on CPU, so actual audio lengths drive the visual timing. Selected diagrams use the isolated Manim generator and repair loop; other beats use FFmpeg/Pillow cards, gentle Ken Burns motion, openly licensed Wikimedia Commons images when available, and transparent pop-up objects from licensed PNGs or local illustrations. If an image cannot be sourced, the local artwork still renders. Procedural instrumental music is mixed quietly beneath normalized narration. SRT and VTT captions are generated from beat and sentence timing, and a manifest records image sources and fallback counts.

Install the Kokoro model files on a fresh machine before rendering lessons:

```bash
scripts/setup-education.sh
```

Model files stay in ignored `data/models/`. The setup script verifies the voice model after download. Educational rendering is English-only for now. Captions within a beat use word-proportional timing, so they are approximate; voice and visual beat boundaries use measured audio durations. The generated music is a local procedural instrumental bed, not a downloaded song or a claimed music-model output. Arbitrary AI-generated object cutouts are a planned enhancement.

## Rendering engine

[Watch the generated nine-second demo](examples/cinetra-demo.mp4).

A working Phase 0–1 local video compiler: prompt → Manim code → isolated render → validation → bounded repair → template fallback. Revideo supplies a second deterministic motion template. FFmpeg normalizes and joins the clips. There are no metered video providers or Remotion dependencies.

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

The originally proposed Qwen endpoint returned HTTP 410 on September 25, 2026. The larger Llama vision endpoint timed out in our check; the 11B model successfully described a rendered frame.

Eight HTTP attempts per job by default (`render --max-calls 8`), including failed/retried calls. The shared in-process limiter spaces requests at 40/minute per model with two concurrent requests maximum, bounded exponential backoff, and no paid-provider failover. The limiter is in-process; the website has a single render worker. Running an independent CLI concurrently adds a separate limiter, so do not run both for live inference if the account quota is tight.

## Artifacts and guarantees

- Strict Pydantic scene/style contracts and the shared `render(scene_spec, style) -> Path` protocol.
- Per-attempt source, logs, three sampled frames, bounds findings, and per-scene reports. A report marks any fallback explicitly.
- Three generated render attempts maximum, then one known-good title template. LLM/network errors also lead toward the fallback. A fallback failure fails the job.
- A blank-frame heuristic at 20%, 50%, and 80%; object bounds checked during animation and at completion; duration, dimensions and FPS checks. Vision receives error context and a sampled image when a render exists. These are engineering checks, not a proof of semantic correctness or exhaustive visual QA.
- Generated code runs under Linux bubblewrap with no network, no credentials, read-only Python/system libraries and only its own attempt directory writable, plus CPU/memory/file-size limits and a wall timeout. It fails closed if isolation cannot start. Use stronger container/cgroup isolation before exposing arbitrary prompts as a public multi-tenant service.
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

The website now has a limited script-first lesson planner and visual router. It is not yet a factual research engine: topic-only scripts need human fact review, and Wikimedia images may be illustrative rather than evidence for a claim. The legacy CLI still wraps short animations. No paid video aggregator, Remotion, or local photorealistic image generation is used. Initial hosting is this Lightning studio.

Source patterns inspected before implementation:

- [short-video-maker](https://github.com/gyoridavid/short-video-maker), commit `9bb9a21`: `ShortCreator.ts` separates queue orchestration from injected media services.
- [content-machine](https://github.com/45ck/content-machine), commit `46cfe45`: `src/core/pipeline.ts` carries explicit script/audio/visuals/render stages and artifacts. Its current source already includes routing policies; the initial notes understated this prior art.
- [OpenReels](https://github.com/tsensei/OpenReels), commit `edc1c97`: provider abstraction and structured-output handling in `src/providers/llm/base.ts`.
- [Revideo rendering API](https://midrender.com/revideo/docs/api-reference/renderer/renderVideo): local headless rendering with project variables. Installed Revideo 0.11.0 packages declare MIT licensing.

No prior-art implementation code was copied. Claims about future Remotion licenses, Sora dates, universal provider credits and generative-video prices were not needed for this implementation and are not treated as verified facts.
