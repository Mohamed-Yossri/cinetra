# Cinetra — development handoff

Updated September 26, 2026. Read AGENTS.md first. Never include credentials, raw HTTP headers, account data or render logs in this file.

## Product and user decisions

The user wants **idea/script → fun explainer or educational video**, on the existing website. Both modes share audience, explanation depth, target length and voice controls; tone and depth primarily affect the script. Videos only: do not expand this into quizzes or a course platform.

The first visual benchmark is clean explanatory motion: consistent colors, readable labeled diagrams, purposeful animation and clear narration. Creator references supplied by the user are quality references, not a request to copy scripts, branding or illustrations. More elaborate character animation and documentary footage are not current capabilities.

Budget: $0 video APIs. NIM free-tier credits are scarce and capped. Use the existing Lightning L4 (~23GB usable VRAM), CPU environment and installed Kokoro model. **Do not download large models or run heavy inference on the user's Windows computer.** English is primary; Arabic is optional future work, requiring actual voice, pronunciation, caption and RTL testing before offering it.

## Repository and remote work

The studio root `/teamspace/studios/this_studio` is the repository and also the machine home. Do not create a nested project there. The local Windows checkout is for lightweight edits; isolated test copies can use `/tmp` on Lightning with the existing venv and a link to `data/models/kokoro`. Use a separate `CINETRA_DATA_DIR` and `PYTHONPATH` for those tests.

Repository: https://github.com/Mohamed-Yossri/cinetra
Website: https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai

The user's existing local Codex session can run SSH commands on Lightning. A second Codex login on the remote host is unnecessary. Keep OpenAI credentials on the local device.

User authorization includes committing/pushing completed changes. Commit author: `mohamed-yossri <mohamed-yossri@users.noreply.github.com>`. Verify the authenticated GitHub account and repository push access before publishing; do not assume an account from global configuration is correct.

## Latest deployment

The latest deployed code is the planning fix `9066928`, including the quality-review implementation `a84b5e1`, published to GitHub `main`. Before the initial quality-review update, the repository was clean, no web/worker processes were running, and there were no queued/rendering jobs. A SQLite backup was created under ignored `data/backups/`. Migration `0003_planningreservation` and static collection completed successfully. The application runs through `scripts/start-app.sh` in a detached session; its supervisor PID and private log are under `data/`.

Post-deployment HTTP checks passed for the public homepage, sign-in page, demo MP4/VTT, CSS and JavaScript. The worker heartbeat was fresh, exactly one render worker was running, and the planning API key was configured. This verifies service availability, not interactive browser acceptance. Availability still follows the Lightning studio's running state.

The studio's saved GitHub HTTPS credential could not pull. The local checkout successfully pushed the commit, then transferred an incremental `git bundle` over SSH. The studio fetched the bundle into `origin/main` and fast-forwarded to that published commit. No credentials were copied. For future updates, use the same approach if remote authentication is still unavailable: first push and verify the exact local revision, bundle commits since the studio's current revision, transfer the bundle, verify a clean studio checkout, fetch it and merge with `--ff-only`. Never force-reset a dirty studio checkout or copy Codex authentication files there.

## Current implementation

- **Versioned approved plans:** new website jobs use version 3, including executable visual recipes, actions, labels, numerical parameters and illustration prompts. `LessonPlan.approval_json()` preserves exact legacy v1/v2 hashes. Authored words/punctuation stay in order; whitespace is normalized. Known mathematical mechanisms have local recipes; an incomplete visual design for another topic retains narration and asks for redesign instead of inventing cards.
- **Reference material:** `research.py` uses one fixed English Wikipedia endpoint, at most three ranked excerpts, an 8-second caller deadline, 512KB response cap, no redirects/retries and at most two outstanding network tasks. Source links must match the returned titles. This attaches review material; neither retrieval nor model associations establish factual correctness. Edited narration clears old source associations.
- **Visuals:** `concept_motion.py` animates classification/margins, radial feature lifting, explicit charts, orbits and waves. `lesson_revideo.py` executes trusted object/process/signal/comparison/photo/cutout/illustration motion. Mathematical templates are labeled illustrative. `visual_runtime.py` rejects static scene middles; it is not semantic or aesthetic QA. Failed essential visuals stop v3 exports with a safe error, never card substitution. Legacy approvals retain their original fallback behavior. Custom generated Manim has two attempts per scene, up to four scenes and eight HTTP calls per job; no vision calls or title fallback consume this path's budget.
- **Audio/captions:** installed Kokoro ONNX exposes `waveform` and `duration`. Three English voices are offered. Native phrase timing is used only when full-text, cue and reported phonemes agree exactly; `captions.py` explicitly reports estimated fallback otherwise. Do not call this independently verified word alignment. Narration audio is checked for finite samples, silence and clipping. Visual tails use a frame clock; caption offsets use measured encoded clips.
- **Exports:** MP4, SRT/VTT, full image attribution, reference notes and per-beat actual-renderer/fallback/timing metadata. A private ZIP endpoint includes fixed known deliverables, never render logs or arbitrary paths. Credits are no longer truncated to 180 characters.
- **Web lifecycle:** a shared local advisory lock serializes edits/approval/cancel/delete/worker claim. Approval checks the hash actually shown on the review page. Retry retains the original hash/timestamp and refuses modified plans. Render and planning quota ledgers survive project deletion. Planning defaults: 5/user/day, 20/studio/day, at most 3 attempts per draft, with request timeout/deadline limits. Authored scripts can fall back locally after planning quota exhaustion. Existing render quotas remain. Job admin is view-only; user administration still supports account recovery.
- **Rendering isolation:** generated Python writes only a sandbox child directory. Trusted logs/normalized files remain outside it. Output extraction rejects symlinks, nonregular/oversized files and excessive directory trees. Raw generated media is decoded in a fresh bubblewrap environment with no network and only its input, runtime libraries and output directory mounted. Subprocess output/lifetime are bounded. This is still not complete multi-tenant cgroup isolation.
- **Website:** both modes expose the same controls, reference/label review, one approval, progress, retries and private downloads. Pagination exposes all projects. Finished duration comes from the manifest rather than a word estimate.

## Environment and commands

Python 3.11 in `.venv`; Node 22; FFmpeg; Manim; bubblewrap; Kokoro ONNX CPU narration. Source paths, not another virtualenv, select test code via `PYTHONPATH`. Secrets remain environment-only and must never be printed. The Lightning SDK has previously emitted auth headers; avoid it, or suppress BOTH stdout/stderr around imports and calls.

```bash
.venv/bin/python -m pytest -q --tb=short
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
scripts/start-app.sh
```

Do not launch duplicate live web/worker processes. Inspect running processes and active jobs before restarting. Apply migrations and collect static files on update. Migration `0003_planningreservation` is additive. Keep database backups in ignored runtime storage. `.gitattributes` preserves Linux line endings for scripts edited on Windows.

`scripts/render-benchmark.py` prints a source-noted water-cycle storyboard. `--approve` renders it using only local voice and trusted diagrams; choose a fresh output directory. It consumes no NIM credits and performs no image search.

## Verification and honest limits

The initial baseline passed 16 pipeline and 14 web tests. The quality-review pipeline suite passed **113 tests**, including caption mapping, reference responses, approval compatibility, planning deadlines, malicious artifacts, subprocess stdin isolation and real trusted motion scenes. Its web suite passed **29 tests**, including the public demo/caption route regression. Tests ran in an isolated Lightning data directory with API credentials removed. Django checks and migration consistency checks passed. That initial review used no live NIM calls; it did not establish that idea-only drafting worked with the live provider. The follow-up below corrects that verification gap.

The source-noted water-cycle benchmark renders a **39.621-second, 1280×720 narrated MP4**, with three trusted motion layouts, zero LLM calls and zero visual fallbacks. Two beats use validated native phrase timing; one honestly reports estimated timing. Sampled final frames from all three scenes are legible without clipped labels. The diagrams are simple labeled nodes/arrows, not rich illustrations. The homepage serves this output at `/demo.mp4` with `/demo.vtt`; committed copies live in `examples/`. Full listen-through and fresh interactive browser QA were not performed: the browser tool reported no available browser. Node syntax and an interaction harness passed; those checks are not equivalent to a browser session.

The current visual follow-up installs Z-Image-Turbo only on Lightning, in a separate ignored `data/illustration-env` with approximately 31GB of pinned model files. Actual 512px generation succeeded: 40.359s model load, 60.918s generation, 118.572s total and 12,468MiB peak Torch-reserved VRAM. An identical retry reused the same image hash in 0.019s; GPU memory was released afterward. The provider is offline at render time, uses Safetensors without remote model code, fixes seed/palette/recipe, and records provenance. Generated stills are visibly labeled and animated by Revideo. BiRefNet/background removal and ACE-Step are still uninstalled future work. Read `docs/quality-review.md` for source links and limits.

Remaining limits: Wikipedia search can return tangential sources and misses primary-source depth; source attachment is not fact checking. Image selection/generation is automatic after approval, so visual asset previews remain work. Narration pronunciation and exact audio fidelity require listening on representative material. Some captions intentionally use estimated timing. Procedural music is basic. Generic Revideo processes/comparisons are schematic shapes, not bespoke character animation. Custom diagrams need semantic review. Arabic, generated transparent cutouts and learned music are not working features. Email delivery and aggregate render cgroup quotas remain public-launch work. Do not describe the system as production-perfect or equivalent to a professional animation studio.

## Idea-only planning failure follow-up

The user reported the generic planning error for “how svm works in machine learning.” A bounded live reproduction timed out with the old 15-second request configuration. Nemotron 3 defaults to reasoning; web planning now explicitly disables it using the documented model-family request option, allows 30 seconds per request, and starts the shared 45-second budget at the first model call rather than before reference lookup. Code generation and vision retain their existing reasoning settings.

`NIMError` carries only safe categories. Empty final answers and truncated responses cannot become narration. Exhausting the attempt cap after a provider timeout retains the timeout category. The web form keeps entered values, gives a specific actionable error, and logs only a whitelisted category and exception class. An unconfigured idea-only request stops before lookup or reservation; authored scripts still work locally. Failed API requests still count toward the quota ledger.

The corrected live SVM diagnostic produced a 262-word, ten-beat plan in 27.2 seconds using two model calls. One original timeout request was used to reproduce the failure. All **127 pipeline tests and 34 web tests pass** with API keys removed in staging. New regressions cover real request options, delayed first use, shared deadlines, reasoning-only/truncated output, retained timeout causes, safe provider errors and idea-only web drafting.

After deployment and a safe service restart with no active render, a real HTTPS signup and CSRF-protected form submission to the public website succeeded using the exact SVM topic and an empty script. The live provider produced a **291-word, 11-beat draft in 25.5 seconds**, redirected to review, and left approval unset. Only the temporary test account, its draft and its session were removed afterward; existing accounts/projects and quota ledgers were preserved. The worker heartbeat remained healthy. This validates the actual HTTP form workflow; it is not visual browser QA, a factual-content evaluation or a finished SVM video. Do not replace this evidence with fake-provider tests when changing planning request configuration again.
