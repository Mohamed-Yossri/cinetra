# Cinetra — continuation handoff

Last updated: September 25, 2026. This file is the source of continuity for a new coding agent. Never put credentials or raw auth logs here.

## What the user wants

Cinetra turns prompts into inexpensive videos by compiling and routing scenes to deterministic renderers, not by generating every frame with a metered video model. The important pieces are shared scene/style contracts, a reliable repair loop, one storyboard approval, and FFmpeg composition. The user wants a real website with simple sign-up/sign-in, reuse of established software, and ongoing GitHub pushes under `Mohamed-Yossri` / `mohamed-yossri`.

The **entire studio root is the project**: `/teamspace/studios/this_studio`. An initial nested `cinetra/` folder was removed at the user's request; all project files now live at root. The original `main.py` hello-world was removed with permission. `src/cinetra` remains the Python package.

## Current capabilities

- Pydantic `SceneSpec`, `StyleContract`, `Storyboard`; frozen/extra-forbid contracts; exported schemas.
- Shared backend protocol `render(scene_spec, style) -> Path`.
- NVIDIA OpenAI-compatible client, per-model request pacing around 40/minute, two-request semaphore, bounded retries and per-job HTTP-attempt budget.
- Manim generated Python with compile/runtime diagnostics, three sampled frames, blank-frame heuristic, animation/final object-bounds checks, duration checks, image + error vision diagnosis when frames exist, bounded code repair, deterministic title fallback.
- Linux bubblewrap isolation with minimal read-only runtime mounts, no host home/workspace or secrets, no network, per-attempt write directory, CPU/address-space/file-size limits and a wall timeout.
- Revideo 0.11.0 **trusted motion template only**, behind the same Python interface. Explicit Vite prebundling fixes duplicated Revideo core context. Do not remove the `optimizeDeps.include` / dedupe options casually. Telemetry disabled.
- FFmpeg normalizes dimensions/FPS/pixel format/timing, supplies silent stereo audio and concatenates clips.
- A real website: landing page, email/password registration/login/logout, password change, private dashboard, project creation, mode/aspect/theme choices, scene editing, approval, queue/progress, playback/download, storyboard JSON export, retries, queued cancellation, deletion.
- Django built-in auth/session/CSRF/password validation; owner checks on every project route. No hand-built password crypto.
- Persistent SQLite render queue plus one separate worker. Single-worker file lock; stale `rendering` jobs become failed on worker restart. Approval uses a storyboard hash. Local quota accounting is serialized and recorded in a separate ledger so deleting a project cannot replenish quota.
- Responsive desktop/mobile UI; mobile account menu. Real browser tests with Puppeteer use Revideo's existing dependency.

## Important scope limits

- Videos are **silent**. No TTS/narration, music, alignment or captions yet. `audio_lufs` is reserved; no loudness processing of real narration exists.
- This is not a general multi-scene planner. The web form makes one user-described scene plus an optional 3-second Revideo outro. CLI imports hand-authored scene lists.
- No automatic cheapest-capable router, stock search, image generation, metered-video aggregator or Remotion is implemented.
- Fallbacks are useful safe title cards, not semantic substitutes for every requested visual. Web completion explicitly reports fallback count.
- Sampled image checks and object bounds are engineering checks, not comprehensive aesthetic/semantic QA. Generated code is asked to follow fonts/colors, but exact palette compliance is not fully validated.
- Isolation is useful for this controlled studio; this has not undergone a production multi-tenant security review. No cgroup-wide PID/memory accounting or distributed quota coordinator.
- Sign-up does not verify email ownership. No SMTP/email reset workflow is configured. Password change works; admin CLI recovery is available. Do not advertise email reset until it is implemented and tested.
- Static UI fonts currently load from Google Fonts, with sans-serif fallbacks. All product functions work without those font requests.

## Directory map

```
AGENTS.md                  short instructions for agents
HANDOFF.md                 this document
README.md                  usage / setup / limitations
manage.py                  Django management entry point
pyproject.toml             Python package and dependencies
requirements.lock          exact installed Python versions (editable project excluded)
src/cinetra/
  contracts.py             scene/style/storyboard validation and Renderer protocol
  nim.py                   model IDs, budget, rate limiter, retry logic
  manim_backend.py         codegen/repair, sandbox runner, deterministic fallback
  revideo_backend.py       parameterized Node renderer wrapper
  media.py                 FFmpeg, ffprobe, frame QA and composition
  process.py               timeout cleanup including detached Chromium descendants
  cli.py                   draft/import/review/approve/render CLI, progress callback
  site/
    settings.py            Django settings; ignored data directory / secret setup
    models.py              jobs, auth attempt throttle, append-only quota reservations
    forms.py               signup/signin and project form
    views.py / urls.py     owner-scoped HTTP UI actions
    services.py            board creation and queued render execution
    management/commands/render_worker.py
    templates/site/        server-rendered pages
    static/site/           CSS and small progressive JS
    migrations/            checked-in database migrations
    tests.py               web auth/security/workflow tests
revideo/                   pinned package.json, package-lock, template, Node renderer
schemas/                   generated Pydantic JSON schemas
examples/                  mixed storyboard, real 9-second demo and validation metadata
scripts/                   setup/start scripts, browser smoke test
tests/test_core.py         real render failures/repair/isolation/budget tests
docs/reuse-research.md     evaluated prior art and actual reuse decisions
```

Ignored runtime directories: `data/`, `jobs/`, `.venv/`, `node_modules/`, studio config/caches/dotfiles. Root is also the studio's home, so `.gitignore` uses an allowlist. Never run a broad forced add.

## Runtime, dependencies and keys

- Lightning machine has an NVIDIA L4 with ~23GB VRAM. Current deterministic renderers do not need the GPU. Do not download huge local models without a reason.
- Python 3.11 in `.venv`, Node 22.14 currently installed, FFmpeg and Cairo/Pango/system fonts installed. Chromium runtime libraries installed.
- Lightning relocates `.venv` and uv packages using symlinks. The renderer sandbox needs copied package files (`uv pip install --link-mode copy`). Dependencies were installed that way. Interpreter alias mounts in `sandbox_render` handle the Lightning-managed Python symlink.
- After moving the repository from nested folder to root, Python editable install and venv script shebangs were updated. Prefer `.venv/bin/python -m pytest` if any old executable path reappears.
- Available environment secret names: `NVIDIA_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`; only NVIDIA is currently used. `NVIDIA_NIM_API_KEY` is accepted as an alias. Never log values.
- Code model: `nvidia/nemotron-3-super-120b-a12b`. Original proposed Qwen coder endpoint returned HTTP 410 and was absent from the account catalog. A live Nemotron-generated orbit succeeded on first attempt.
- Vision model: `meta/llama-3.2-11b-vision-instruct`; successfully read a rendered frame. 90B vision timed out. Configurable through `CINETRA_CODEGEN_MODEL`, `CINETRA_VISION_MODEL`, `NVIDIA_NIM_BASE_URL`.
- Default CLI budget: 8 HTTP attempts/job; web: 6. Credit balances are not programmatically established. "$0" means no metered video-generation routes; NIM credits and Lightning hosting are separate.

## Start, stop and test

```bash
cd /teamspace/studios/this_studio
scripts/start-app.sh                 # both services, foreground supervision
# Or separate terminals:
CINETRA_HTTPS=1 scripts/start-web.sh
scripts/start-worker.sh

.venv/bin/python -m pytest -q
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput
node scripts/browser-smoke.mjs       # creates a test account + template render, no API calls
```

`CINETRA_TEST_URL` points the browser test to another base URL; `CINETRA_TEST_MODE=generated` uses actual NIM credits. Do not repeatedly run the generated case unnecessarily. Browser artifacts and the test account identifier are saved under `data/browser/`, which is ignored.

The website runs on port **8080** behind Gunicorn with one threaded worker. The rendering queue is a separate Django management command. Do not start duplicate services. The endpoint is:

**https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai**

An endpoint named `Cinetra` was added using Lightning SDK `Studio(create_ok=False).add_ports({'Cinetra':8080})`, with auto-start left off. HTTPS returned 200 and the Cinetra page. Availability follows the studio lifecycle; no auto-sleep or billing settings were changed. After a machine restart, run `scripts/start-app.sh`.

Set `CINETRA_HTTPS=1` for secure session/CSRF cookies through Lightning. The combined script does this automatically on Lightning; use `CINETRA_HTTPS=0` for ordinary local HTTP testing. Allowed hosts/origins are limited to localhost and the exact current studio endpoint (derived from `LIGHTNING_CLOUDSPACE_HOST` and `PORT`); override through `CINETRA_ALLOWED_HOSTS` / `CINETRA_TRUSTED_ORIGINS` for a dedicated deployment. HTTPS termination is at Lightning, so Django's deploy check warns about application-level SSL redirect/HSTS unless explicitly configured. Do not blindly trust forwarded-proto headers on an unrestricted direct port.

Configuration: `CINETRA_DATA_DIR`, `DJANGO_SECRET_KEY`, `CINETRA_DEBUG`, `CINETRA_DAILY_LIMIT` (20), `CINETRA_USER_DAILY_LIMIT` (5), `PORT` (8080). The Django secret is generated once into ignored `data/django-secret` with restrictive permissions if not supplied. SQLite and its users persist in `data/cinetra.sqlite3`. Back up `data/` before destructive changes.

Admin account creation is manual (`.venv/bin/python manage.py createsuperuser`); do not invent an owner password or commit one.

## Verification performed

- Render engine: 13 tests covering contracts, approval hash changes, real compile/blank/clipped failures, successful fake-provider repair, fallback attempt cap, sandbox restrictions, API-call cap, detached-process timeout cleanup, 40 RPM pacing retry accounting, and explicit-template vs repair-fallback reporting.
- Web: 13 tests covering signup/login/logout/hashing, weak/duplicate signup rejection, CSRF, cross-account isolation, approval/edit rules, cancel/delete, budgets, quota persistence after deletion, worker refusal of altered approval, download gating, HTML escaping and exact-origin CSRF checks.
- Live public web AI render: completed using 1 NIM request, 0 fallbacks.
- Browser: real Chromium signup → create template scene + outro → review → approve → actual render → valid MP4 download → mobile layout → logout → login. No browser JS errors. The same 9-check flow passed through the public HTTPS endpoint after the final fixes. Screenshots inspected on desktop and at 390px mobile width.
- Earlier mixed-engine demo: 9.024 seconds, 640×360/24fps H.264 + silent 48kHz AAC. A separate 1280×720/30fps mixed CLI render passed metadata/frame checks.
- Core tests were re-run after root relocation: all 13 passed (51.22s).

## GitHub status and author preference

Local Git was initialized on `main`; author name is `mohamed-yossri` with `mohamed-yossri@users.noreply.github.com`. Intended repository is `Mohamed-Yossri/cinetra`; create private by default unless the user directs otherwise or a repository already exists.

GitHub authentication is now verified as **`Mohamed-Yossri`**. The user completed the interactive login and explicitly said to continue. Repository: **https://github.com/Mohamed-Yossri/cinetra**, created private; remote `origin` uses HTTPS. The initial implementation commit `5a7104f` was pushed successfully to `main`, and its local/remote hashes were verified. Check `git status`, `git log -1` and `git ls-remote origin` for exact local/remote state. Continue committing and pushing completed changes as requested by the user.

The original terminal account was `jocraft` and the separate connector account was `abdalllah-mamdouh`; do not accidentally use those. `GH_CONFIG_DIR` points to `/home/zeus/.config/gh`. `gh auth setup-git` configures HTTPS Git credentials without putting a token into the remote. The machine also had a stale global `credential.https://github.com.username=jocraft`, which initially broke pushes even after login. A repository-local override is now set to `Mohamed-Yossri`; normal Git access works. If this reappears, run `git config --local credential.https://github.com.username Mohamed-Yossri` rather than embedding a token in the URL.

## Security incident to remember

During an SDK port lookup, the installed Lightning SDK unexpectedly enabled verbose HTTP debug logging and printed an auth header into tool output. Further output was suppressed, and the user was told to rotate that **Lightning API key**. It was not copied into project files or Git. Do not reproduce the header or its value. When using the SDK, redirect both stdout/stderr to `/dev/null` during import and calls, and print only explicitly selected public fields after the context ends.

## Recommended next work

1. Keep making focused commits and pushes under Mohamed-Yossri, and update this handoff with each material milestone.
2. Improve actual animation quality and semantic/visual QA before adding more backends. Existing blank/bounds checks are intentionally limited.
3. Add Kokoro narration and alignment as an explicit next milestone, reusing inspected projects where appropriate and verifying licenses. Reserve real audio loudness targets, sync durations, then captions.
4. Add genuine multi-scene planning and cheapest-capable routing only once rendering quality is sufficiently tested. Preserve the single approval gate and honest per-scene costs.
5. For a broader public launch: verified email/recovery delivery, stronger abuse controls/isolation, worker lifecycle monitoring, database/backups, and distributed quota coordination as needed. Do not call the current studio a finished production SaaS.
6. Aggregator choice (fal vs Replicate), music, Arabic/bilingual v1 scope and paying-user licensing decisions remain open. No adapter or license commitment was made.
