# Cinetra agent entry point

Read `HANDOFF.md` before changing code. Read `README.md` for commands and `docs/reuse-research.md` for assessed prior art.

## User requirements

- The studio root **is the repository**. Do not put the project in another `cinetra/` directory. `src/cinetra/` is the Python package, not a second workspace.
- GitHub owner: `Mohamed-Yossri` (user supplied `mohamed-yossri`). Commit as `mohamed-yossri`. The user authorizes committing and pushing completed work. Verify the authenticated account before publishing; this environment originally had unrelated GitHub accounts.
- Keep `HANDOFF.md` current so another agent can continue without conversation history.
- Build a usable website, with simple sign-up/sign-in and real video workflows. The product is idea/script → **fun explainer or educational video**. Both modes share audience, depth, three target lengths and voice controls; their difference is script tone. Videos only, no quiz/course product.
- Target English first. Arabic is optional and must not be offered as working until its voice, pronunciation, captions and right-to-left layout have been verified. Keep models, heavy downloads, inference and rendering on the Lightning L4 (about 24GB); the user's Windows computer is for lightweight code editing only.
- Deterministic rendering first. No paid video provider or paid fallback. NIM calls consume limited free-tier credits and must be capped.
- Exactly one storyboard approval before rendering a new job. After approval, repair/render/compose run unattended. Retry may only reuse the same approved storyboard.

## Rules specific to this repository

- Never commit studio dotfiles, keys, tokens, databases, accounts, render logs, local jobs, caches or virtual environments. Root is also the machine home: `.gitignore` intentionally allows only explicit project paths.
- Never print environment values or SDK authentication headers. The installed Lightning SDK can enable verbose HTTP logging; suppress **both stdout and stderr** around imports and calls. Return only selected nonsecret fields.
- Keep generated Manim code behind bubblewrap. Do not remove isolation to make a render pass. Revideo runs a trusted template only.
- All web job reads/writes/downloads must enforce owner checks. Keep Django CSRF protection, secure cookies on HTTPS, and the quota ledger.
- Validate changes with relevant tests. Do not repeatedly spend live API credits to test code that can use fakes/templates.
- Keep educational jobs audio-timed: measured Kokoro narration determines beat lengths. The approved plan includes the exact script and visual route; never rewrite it after approval. Preserve the old animation jobs for compatibility.
- Plan version 2 covers mode, audience, voice, reference material and reviewed layout labels. Version-1 approval hashes remain compatible through `LessonPlan.approval_json()`. Never silently invalidate old approvals or let new fields escape the hash.
- Use trusted sequence/comparison/cycle templates for reviewed structured diagrams; generated Manim remains bounded and isolated. A failed diagram must not become an invented scientific mechanism.
- Reference excerpts and generated source associations are material for review, not automated fact checking. Do not present an illustrative image as evidence. Export full image credits with the video package.
- Do not add paid-video adapters or broad infrastructure without checking render quality and the user's $0 video-API goal. NIM free-tier calls remain capped and scarce.

## Main commands

```bash
.venv/bin/python -m pytest -q
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
scripts/start-app.sh
```

No agent delegation is required by these instructions.
