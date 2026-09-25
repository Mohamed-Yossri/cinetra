# Cinetra agent entry point

Read `HANDOFF.md` before changing code. Read `README.md` for commands and `docs/reuse-research.md` for assessed prior art.

## User requirements

- The studio root **is the repository**. Do not put the project in another `cinetra/` directory. `src/cinetra/` is the Python package, not a second workspace.
- GitHub owner: `Mohamed-Yossri` (user supplied `mohamed-yossri`). Commit as `mohamed-yossri`. The user authorizes committing and pushing completed work. Verify the authenticated account before publishing; this environment originally had unrelated GitHub accounts.
- Keep `HANDOFF.md` current so another agent can continue without conversation history.
- Build a usable website, with simple sign-up/sign-in and real video workflows. The current product focus is script-first educational 16:9 videos with selectable depth and three target lengths, local narration/music, visual beats, and source-aware images.
- Deterministic rendering first. No paid video provider or paid fallback. NIM calls consume limited free-tier credits and must be capped.
- Exactly one storyboard approval before rendering a new job. After approval, repair/render/compose run unattended. Retry may only reuse the same approved storyboard.

## Rules specific to this repository

- Never commit studio dotfiles, keys, tokens, databases, accounts, render logs, local jobs, caches or virtual environments. Root is also the machine home: `.gitignore` intentionally allows only explicit project paths.
- Never print environment values or SDK authentication headers. The installed Lightning SDK can enable verbose HTTP logging; suppress **both stdout and stderr** around imports and calls. Return only selected nonsecret fields.
- Keep generated Manim code behind bubblewrap. Do not remove isolation to make a render pass. Revideo runs a trusted template only.
- All web job reads/writes/downloads must enforce owner checks. Keep Django CSRF protection, secure cookies on HTTPS, and the quota ledger.
- Validate changes with relevant tests. Do not repeatedly spend live API credits to test code that can use fakes/templates.
- Keep educational jobs audio-timed: measured Kokoro narration determines beat lengths. The approved plan includes the exact script and visual route; never rewrite it after approval. Preserve the old animation jobs for compatibility.
- Do not add paid-video adapters or broad infrastructure without checking render quality and the user's $0 video-API goal. NIM free-tier calls remain capped and scarce.

## Main commands

```bash
.venv/bin/python -m pytest -q
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
scripts/start-app.sh
```

No agent delegation is required by these instructions.
