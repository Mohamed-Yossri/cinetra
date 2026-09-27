# Cinetra agent entry point

Read `HANDOFF.md` before changing code. Read `README.md` for commands and `docs/reuse-research.md` for assessed prior art.

## User requirements

- The studio root **is the repository**. Do not put the project in another `cinetra/` directory. `src/cinetra/` is the Python package, not a second workspace.
- GitHub owner: `Mohamed-Yossri` (user supplied `mohamed-yossri`). Commit as `mohamed-yossri`. The user authorizes committing and pushing completed work. Verify the authenticated account before publishing; this environment originally had unrelated GitHub accounts.
- Keep `HANDOFF.md` current so another agent can continue without conversation history.
- Build a usable website, with simple sign-up/sign-in and real video workflows. The product is idea/script → **fun explainer or educational video**. Both modes share audience, depth, duration preferences and voice controls; their difference is script tone. Automatic duration is the default; approximate targets and time budgets guide scope without padding. Videos only, no quiz/course product.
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
- New website plans use version 4: duration preferences and exact executable visual recipes, actions, labels, numerical parameters and illustration prompts belong to the approval hash. Version-1/version-2/version-3 hashes remain compatible through `LessonPlan.approval_json()`. Never silently invalidate old approvals or let new fields escape the hash.
- New planning runs in `planning_worker`: outline, short draft or sections with continuity context, editorial review, then visual batches. Keep validated checkpoints across interruptions. Reserve every provider attempt in `PlanningCall` before HTTP; retries/deletion must not restore credit. Default bounds are 12 requests per draft and 80 per day for this workflow, plus the existing shared daily project-planning allowance. Keep the current 800-word/36-scene render limit until longer exports have been measured and validated.
- New scenes use trusted mathematical Manim, trusted Revideo motion, licensed images or local illustrations. Required visuals must render and pass a central-frame motion check; never silently substitute slides. Legacy sequence/comparison/cycle and fallback behavior remain for old approvals only. Generated Manim remains bounded and isolated.
- Z-Image-Turbo is installed only on Lightning in a separate illustration environment with pinned public weights. At most two illustrations per plan; cache exact outputs on retry and label them as AI illustrations. It creates stills animated by Revideo, not generative video. Background removal and learned music are not installed capabilities.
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
