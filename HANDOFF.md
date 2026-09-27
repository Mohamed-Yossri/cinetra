# Cinetra — development handoff

Updated September 27, 2026. Read AGENTS.md first. Never include credentials, raw HTTP headers, account data or render logs in this file.

## Product and user decisions

The user wants **idea/script → fun explainer or educational video**, on the existing website. Both modes share audience, explanation depth, target length and voice controls; tone and depth primarily affect the script. Videos only: do not expand this into quizzes or a course platform.

The first visual benchmark is clean explanatory motion: consistent colors, readable labeled diagrams, purposeful animation and clear narration. Creator references supplied by the user are quality references, not a request to copy scripts, branding or illustrations. More elaborate character animation and documentary footage are not current capabilities.

Budget: $0 video APIs. NIM free-tier credits are scarce and capped. Use the existing Lightning L4 (~23GB usable VRAM), CPU environment and installed Kokoro model. **Do not download large models or run heavy inference on the user's Windows computer.** English is primary; Arabic is optional future work, requiring actual voice, pronunciation, caption and RTL testing before offering it.

## Repository and remote work

The studio root `/teamspace/studios/this_studio` is the repository and also the machine home. Do not create a nested project there. The local Windows checkout is for lightweight edits; isolated test copies can use `/tmp` on Lightning with the existing venv and a link to `data/models/kokoro`. Use a separate `CINETRA_DATA_DIR` and `PYTHONPATH` for those tests.

Repository: https://github.com/Mohamed-Yossri/cinetra
Website: https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai
Stable bookmark: https://mohamed-yossri.github.io/cinetra-link/

## September 27 site outage and recovery

The user reported that GitHub Pages loaded but **Open Cinetra** kept loading. The launcher returned HTTP 200, while its Lightning destination timed out. This Studio had been moved to a new machine: `/etc/systemd/system/cinetra.service` was gone, no process listened on port 8080, and the ignored `revideo/node_modules` directory was absent. The Lightning **public cloudspace hostname did not change**, so no launcher URL edit was needed. There were zero queued/rendering jobs. `bash scripts/install-lightning-service.sh` reinstalled and started the web and render worker, and `bash scripts/setup-revideo.sh` restored the pinned renderer packages. The public homepage, sign-in and CSS then returned HTTP 200. A headless browser clicked through the actual GitHub Pages button and reached the Cinetra homepage.

To recover automatically after future machine replacement, Lightning's persistent, ignored `.lightning_studio/on_start.sh` now checks for missing Revideo packages and an inactive `cinetra.service`, then invokes the tracked setup/install scripts. `scripts/enable-lightning-autostart.sh` makes that hook reproducible and idempotent; `scripts/install-lightning-service.sh` calls it. Startup errors go only to an ignored local log, not Git. `bash -n`, two idempotent hook-configuration runs and an active-service no-op passed. A full Studio stop/start has **not** been performed to prove the cold-start path; the live service and browser link were verified now. If the link fails again, inspect `systemctl is-active cinetra.service`, port 8080 and the private `.lightning_studio/logs/cinetra-service.log`; do not copy the log into Git. The GitHub CLI had defaulted to the unrelated `jocraft` account on this fresh machine; it was switched to `Mohamed-Yossri` and verified before publishing.

The GitHub README now has a public-site screenshot, four real SVM video frames,
Mermaid pipeline/architecture diagrams, setup commands and a repository map.
`docs/education-architecture.md` and `examples/cinetra-explainer-demo.md` reflect
the current version-3 pipeline and SVM sample; `docs/quality-review.md` keeps
historical measurements but no longer links the old water-cycle run as the
current demo. The new `docs/images/` files are public example screenshots only;
no account views or private render artifacts are included.

## September 26 website design update

The user found the earlier cream/green orbit-and-cards website too generic and linked the GitHub `ai-web-design` topic page. That page is a collection, not one repository. We reviewed `wrg32786/Ultra-web-design` for preserving real routes/forms during redesign and `nateherkai/scroll-craft` for product-specific imagery, restrained motion and responsive checks; no third-party design code or runtime was added. The site now uses a warm editorial palette, numbered chapter labels, a film viewing section, a matching SVG favicon, and real frames from the public SVM demo instead of abstract orbit artwork. The homepage, sign-up/sign-in page, studio banner/project previews and new-video form preview were updated; existing auth, CSRF, storyboard approval, owner checks and job routes remain intact. CSS is in `src/cinetra/site/static/site/editorial.css` loaded after legacy `app.css`; the Google Fonts import was removed. The real demo still powers the homepage video, credits and reference links. Public sample frames were copied into `src/cinetra/site/static/site/frames/` for static serving. `docs/images/website.png` shows the new public desktop page.

An isolated Django instance using `/tmp/cinetra-design-qa` validated desktop and 390px mobile pages. Browser QA covered homepage, sign-up, sign-in, dashboard and new-video form: signup and signin reached `/studio/`, images loaded, homepage JavaScript had no page errors, and measured horizontal overflow was zero. All 43 website tests and `manage.py check` passed. This does not evaluate video generation quality; no NIM calls or renders were spent on a visual site edit. Before the live deployment there were zero queued/rendering jobs; `collectstatic` and a controlled service restart succeeded. The public homepage, new CSS, image frame and demo MP4 returned HTTP 200 afterward.

The user's existing local Codex session can run SSH commands on Lightning. A second Codex login on the remote host is unnecessary. Keep OpenAI credentials on the local device.

User authorization includes committing/pushing completed changes. Commit author: `mohamed-yossri <mohamed-yossri@users.noreply.github.com>`. Verify the authenticated GitHub account and repository push access before publishing; do not assume an account from global configuration is correct.

## September 26 merge and live-site audit

GitHub `main` advanced through PR #1 to merge commit `6652c2b` (parents `3b7f6dd` and `23c6379`). The friend's `codex/education-quality-review` branch is therefore merged normally, with no unresolved conflict. The Studio was one commit behind and clean; it fast-forwarded to that exact remote revision. `gh` now uses `Mohamed-Yossri`; the old global Git credential username was corrected from an unrelated account. Commit as `mohamed-yossri`.

The merged pipeline passed **275 pytest cases, 1 skipped**, **43 Django web tests**, Django system checks and migration consistency checks. The first full SVM render failed only because ignored `revideo/node_modules` was absent after this Studio restarted; `bash scripts/setup-revideo.sh` restored the pinned packages and TypeScript check. A fresh approved local benchmark then produced a **90.389-second 1280×720/30fps H.264/AAC MP4** under ignored `data/merge-benchmark-20260926-retry/`, with six audio-timed scenes (Revideo illustration, four Manim mechanisms, Revideo process), zero fallback counts and no NIM calls. Sampled scene frames are legible. This is a mixed-renderer integration check, not a complete listen-through or factual review.

Frame review found that recipe v1 converted all generated illustrations to teal/white grayscale; the fruit illustration lost meaningful red/orange colors. Recipe v2 preserves model colors while the prompt uses the approved background and accent. It invalidates only illustration cache entries, not storyboard approvals or other videos. The 101 relevant illustration/visual/Revideo tests pass. The final v2 six-scene export also completed at **90.389 seconds**, with zero visual fallbacks; a sampled output frame shows orange fruit on the approved navy background. Old v1 cache remains ignored and unused by v2.

The merged homepage described an SVM demo, but `examples/cinetra-explainer-demo.mp4` still contained the previous 39.6-second water-cycle example. The verified v2 SVM output and matching VTT now replace those example files. Full generated-image credits and SVM reference notes are committed alongside the demo and linked from the homepage through public, fixed-file endpoints. The focused web endpoint test and Django check passed. After restarting the service, the public homepage, sign-in, sign-up, MP4, VTT, credits and references all returned HTTP 200. These public demo files are intentional; private job downloads still enforce ownership.

The Lightning endpoint initially returned 502 because no app/worker had survived a Studio restart. Port 8080's existing endpoint now has `auto_start=true` and retains the same URL. A root-owned systemd `cinetra.service` is enabled and running; its root-owned launcher reads Lightning's managed environment from PID 1 and drops to the Studio user before running `scripts/start-app.sh`. It stores no secrets in Git or a systemd environment file. `bash scripts/install-lightning-service.sh` reinstalls it if needed. Before restarting, check for active `VideoJob` rows. A controlled `systemctl restart cinetra.service` recovered to HTTP 200; the public homepage, `/signin/` and `/signup/` all returned 200 and the worker heartbeat was under one second old. A full machine reboot has not been performed solely for testing.

Because the code repository is private and GitHub Pages cannot run Django, a separate public static-link repo `Mohamed-Yossri/cinetra-link` now serves `https://mohamed-yossri.github.io/cinetra-link/` (HTTP 200). It contains only a launcher page and a link to the Lightning web app. The private code repo homepage points there. The user should bookmark the GitHub Pages URL; the actual app still runs on Lightning and may have a cold start. This is not a separate paid deployment.

## Earlier deployment history

The earlier deployment used planning fix `9066928`, including quality-review implementation `a84b5e1`, on GitHub `main`. Before that update, the repository was clean, no web/worker processes were running, and there were no queued/rendering jobs. A SQLite backup was created under ignored `data/backups/`. Migration `0003_planningreservation` and static collection completed successfully. The application then ran through `scripts/start-app.sh` in a detached session; that setup was replaced by the systemd service above.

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

The earlier source-noted water-cycle benchmark rendered a **39.621-second, 1280×720 narrated MP4**, with three trusted motion layouts, zero LLM calls and zero visual fallbacks. Two beats used validated native phrase timing; one honestly reported estimated timing. Sampled final frames from all three scenes were legible without clipped labels. The diagrams were simple labeled nodes/arrows, not rich illustrations. The homepage now serves the later SVM output at `/demo.mp4` with `/demo.vtt`; the old water-cycle sample can be reproduced with `scripts/render-benchmark.py`. Full listen-through and fresh interactive browser QA were not performed for that older benchmark; Node syntax and an interaction harness passed but were not equivalent to a browser session.

The current visual follow-up installs Z-Image-Turbo only on Lightning, in a separate ignored `data/illustration-env` with approximately 31GB of pinned model files. Actual 512px generation succeeded: 40.359s model load, 60.918s generation, 118.572s total and 12,468MiB peak Torch-reserved VRAM. An identical retry reused the same image hash in 0.019s; GPU memory was released afterward. The provider is offline at render time, uses Safetensors without remote model code, fixes seed/palette/recipe, and records provenance. Generated stills are visibly labeled and animated by Revideo. BiRefNet/background removal and ACE-Step are still uninstalled future work. Read `docs/quality-review.md` for source links and limits.

Remaining limits: Wikipedia search can return tangential sources and misses primary-source depth; source attachment is not fact checking. Image selection/generation is automatic after approval, so visual asset previews remain work. Narration pronunciation and exact audio fidelity require listening on representative material. Some captions intentionally use estimated timing. Procedural music is basic. Generic Revideo processes/comparisons are schematic shapes, not bespoke character animation. Custom diagrams need semantic review. Arabic, generated transparent cutouts and learned music are not working features. Email delivery and aggregate render cgroup quotas remain public-launch work. Do not describe the system as production-perfect or equivalent to a professional animation studio.

## Idea-only planning failure follow-up

The user reported the generic planning error for “how svm works in machine learning.” A bounded live reproduction timed out with the old 15-second request configuration. Nemotron 3 defaults to reasoning; web planning now explicitly disables it using the documented model-family request option, allows 30 seconds per request, and starts the shared 45-second budget at the first model call rather than before reference lookup. Code generation and vision retain their existing reasoning settings.

`NIMError` carries only safe categories. Empty final answers and truncated responses cannot become narration. Exhausting the attempt cap after a provider timeout retains the timeout category. The web form keeps entered values, gives a specific actionable error, and logs only a whitelisted category and exception class. An unconfigured idea-only request stops before lookup or reservation; authored scripts still work locally. Failed API requests still count toward the quota ledger.

The corrected live SVM diagnostic produced a 262-word, ten-beat plan in 27.2 seconds using two model calls. One original timeout request was used to reproduce the failure. All **127 pipeline tests and 34 web tests pass** with API keys removed in staging. New regressions cover real request options, delayed first use, shared deadlines, reasoning-only/truncated output, retained timeout causes, safe provider errors and idea-only web drafting.

After deployment and a safe service restart with no active render, a real HTTPS signup and CSRF-protected form submission to the public website succeeded using the exact SVM topic and an empty script. The live provider produced a **291-word, 11-beat draft in 25.5 seconds**, redirected to review, and left approval unset. Only the temporary test account, its draft and its session were removed afterward; existing accounts/projects and quota ledgers were preserved. The worker heartbeat remained healthy. This validates the actual HTTP form workflow; it is not visual browser QA, a factual-content evaluation or a finished SVM video. Do not replace this evidence with fake-provider tests when changing planning request configuration again.
