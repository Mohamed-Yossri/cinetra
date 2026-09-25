# Cinetra — continuation handoff

Updated September 25, 2026. This file is for another AI agent to continue without conversation history. Never place credentials, raw auth headers, or runtime user data here.

## The user's goal

Cinetra is now a **script-first educational YouTube-video maker**, built to avoid costly frame-by-frame video generation. A user can enter a topic or supply narration, choose explanation depth and one of three target lengths, review the complete script plus per-beat visual choices, approve once, then receive a 16:9 narrated MP4. Visuals should combine accurate diagrams, still photos with slow motion, and small objects that pop/floats in as the narration discusses them. Theme should fit the subject. Music should fit the theme. Do not market it as copying any named creators.

The user wants a real website with simple sign-up/sign-in and expects focused changes to be committed and pushed to **https://github.com/Mohamed-Yossri/cinetra** as author `mohamed-yossri`. The entire studio root `/teamspace/studios/this_studio` is the repo. `src/cinetra/` is the Python package, not a nested project. The user explicitly wants this handoff updated for another agent.

## Current implementation

The public Lightning website is `https://8080-01m3chr5pk48r89jgpx07ckmq4.cloudspaces.litng.ai`. Django has built-in auth/session/CSRF, private projects, creation, review/edit, one approval gate, SQLite render queue, a separate single worker, progress, download, cancellation/retry/deletion, and quotas. Main UI links point to `/studio/new/lesson/`. The older silent animation creation route `/studio/new/` and CLI remain for existing jobs. The worker accepts both storyboard types.

Educational code added in this pivot:

- `src/cinetra/education.py`: Pydantic `LessonPlan` / `LessonBeat`, strict length/density/route contracts, up to two Manim diagrams, script chunking, one or two bounded NIM planning requests. Supplied narration stays in order. NIM chooses visual route, palette and music mood when available; deterministic fallback handles an authored script if NIM planning fails. Topic-only drafting requires NIM.
- `src/cinetra/education_media.py`: Kokoro ONNX local CPU voice, measured per-beat audio timing, Wikimedia Commons image lookup with an allowlist of public-domain/CC0/CC-BY terms and source provenance, Ken Burns motion, local styled diagram/typography cards, transparent Commons PNG pop-ups with locally drawn transparent fallback, isolated Manim diagrams using the existing codegen/vision repair loop, FFmpeg composition, procedural instrumental bed under normalized narration, SRT/VTT captions, output manifest.
- `src/cinetra/site/forms.py`, `views.py`, `services.py`, `urls.py`, templates: educational form, review/editor, approval validation, rendering dispatch, caption/manifest downloads, image credits. Plan JSON and hash use the same single approval gate as legacy jobs.
- `scripts/setup-education.sh` installs/validates Kokoro model files. They are already present locally in ignored `data/models/kokoro/` (ONNX ~311MB, voices ~27MB). `kokoro-onnx` and `soundfile` are in project dependencies/lock.
- `docs/education-architecture.md` explains the design choices, source links, and quality roadmap. `README.md` and `AGENTS.md` were updated.

Existing foundations remain: `contracts.py`, `nim.py` capped/rate-limited NVIDIA client, `manim_backend.py` sandbox/repair, `revideo_backend.py` trusted title template, `media.py`, `cli.py`, and the website legacy flow.

## What has been verified in this pivot

- A local 15-second two-beat lesson rendered and produced a valid H.264/AAC MP4, local voice, instrumental music, and captions (`data/education-smoke/`, ignored).
- A separate live NIM Manim diagram test rendered an accurate-duration MP4 with one repair and no fallback (`data/education-manim-smoke/`, ignored). It consumed five NIM HTTP attempts in this test; calls may include SDK retries. Manim visuals still need editorial review for text overlap/semantic accuracy. Timing-only repair now skips an unnecessary vision request.
- Wikimedia Commons API lookup returned properly licensed photo and transparent-PNG assets, including source/artist/license metadata. Search relevance is imperfect; final human review remains necessary. Images are illustration, not evidence for a fact.
- 16 Python core/education tests, 14 Django web tests and `manage.py check` passed. The final music tweak was also covered by a three-test education subset. Tests use no NIM credits.
- Full Chromium website lesson flow passed after the front-end fix: signup → script → review → approval → real render → MP4 download → mobile layout → signout → signin, with zero JavaScript errors. `data/browser/result.json` is ignored runtime evidence. The completed live browser job used four NIM HTTP attempts and recorded one Manim fallback plus one missing remote asset; the local illustration kept the output usable. Repair prompting and call budgeting were tightened afterward; do not claim that every generated diagram succeeds.

## Runtime and commands

Python 3.11 `.venv`, Node 22, FFmpeg, Manim, bubblewrap, Kokoro ONNX. NVIDIA L4 (~23GB) is available but current pipeline keeps TTS on CPU and does not install a large image model. Secrets exist only as Lightning environment variables: `NVIDIA_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`. Never print their values. `NVIDIA_KEY` is used for NIM planning and diagram codegen; the other two are not used. NIM model defaults: `nvidia/nemotron-3-super-120b-a12b`, vision `meta/llama-3.2-11b-vision-instruct`. NVIDIA credits are limited. The current web process uses a single worker; standalone CLI inference alongside it has an independent in-process limiter.

```bash
cd /teamspace/studios/this_studio
scripts/setup-education.sh       # on a fresh machine, install/download voice model
scripts/start-app.sh             # web + render worker; avoid duplicate processes
.venv/bin/python -m pytest -q
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
node scripts/browser-smoke.mjs   # real browser/render, consumes planning/Manim credits
```

The active website is served on port 8080 behind Lightning HTTPS. `scripts/start-app.sh` runs as a long-lived exec session; inspect `ps` before launching another copy. The source is mounted directly in this studio, but restart both web and worker after code changes, and run `collectstatic` for JS/CSS changes. `CINETRA_HTTPS=1` is set by the combined script on Lightning.

Ignored runtime state: `data/`, `jobs/`, `.venv/`, caches, logs, Node modules, studio dotfiles. `.gitignore` is an allowlist because the repo root is also the studio home. Never broad-add hidden files. Use explicit project paths / inspect `git status` before committing.

## Current limits and next work

The pipeline **works** but is an initial quality baseline, not a finished editorial engine. The real Manim example showed a mild text/object overlap despite geometric bounds passing. Photo search can pick an illustrative but semantically poor file. Captions within each beat are sentence timed by word proportion; they are not forced alignment. Procedural music is truly generated locally but is a simple instrumental pad rather than a learned music model. Pop-up transparent assets come from licensed PNG search or local Pillow drawings; arbitrary AI-generated photo-object cutouts are not installed. Narration is English with a fixed `af_heart` voice. Facts in topic-only AI scripts are not source-grounded; the review gate requires human fact checking.

Prioritized next work: (1) source-linked factual research/claim review before approval; (2) image preview and semantic selection, then optional local Z-Image-Turbo stills plus MIT BiRefNet cutouts on the L4, sequential/cached, after measuring actual VRAM/runtime; (3) forced alignment, pronunciation overrides, voice choice and audio QC; (4) pacing, transitions, citations in final video, visual QA for overlap/contrast/long static stretches; (5) operational hardening for public multi-tenant use. `docs/education-architecture.md` has source links and rationale. ACE-Step 1.5 is a candidate for richer local instrumental music but is not installed. Do not claim these future models are currently working.

## Git and security notes

The repository is private under `Mohamed-Yossri`; GitHub auth was completed by the user. The machine previously had unrelated terminal/connector accounts. A repository-local Git credential username override is set to `Mohamed-Yossri` to bypass a stale global GitHub username. Push finished changes with normal `git push`; verify `git ls-remote origin` afterward. Commit author should stay `mohamed-yossri <mohamed-yossri@users.noreply.github.com>`.

An installed Lightning SDK previously printed an auth header into tool output when imported. The user was told to rotate that Lightning API key. Do not use the SDK for this task unless stdout **and stderr** are suppressed around import/calls, and never copy tokens into files or chat. No project key is committed. Generated Manim code must remain bubblewrap isolated and without network/host secrets; the existing sandbox is not a full production multi-tenant security boundary.
