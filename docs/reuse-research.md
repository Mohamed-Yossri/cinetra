# Reuse assessment

Reviewed September 25, 2026. We inspected source as well as descriptions. This is an assessment of components relevant to the present system, not a claim that every available product was evaluated.

| Project/component | What was inspected | Decision |
| --- | --- | --- |
| [short-video-maker](https://github.com/gyoridavid/short-video-maker) `9bb9a21` | `src/short-creator/ShortCreator.ts`, service separation and render pipeline | Useful reference for future Kokoro/Whisper/Pexels integration. Its Remotion-heavy pipeline does not directly supply Cinetra's Manim repair loop. No source copied. |
| [content-machine](https://github.com/45ck/content-machine) `46cfe45` | `src/core/pipeline.ts`, staged artifact interfaces and provider routing options | Adopted the idea of persistent stage artifacts. Current source already has routing policies; the original project notes understated the prior art. Do not claim routing itself is unique. No source copied. |
| [OpenReels](https://github.com/tsensei/OpenReels) `edc1c97` | `src/providers/llm/base.ts`, provider abstraction and structured-generation fallback | Useful for later swappable TTS/image/music providers. No source copied. |
| [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template) | Current repository documentation: FastAPI, React, SQLModel, PostgreSQL, auth, Docker | A viable reuse candidate for a larger SaaS. We did not adopt its full stack because this initial Lightning deployment needs neither a separate frontend build nor PostgreSQL. |
| [Django 5.2](https://docs.djangoproject.com/en/5.2/topics/auth/default/) | Official authentication and deployment documentation | **Directly reused** its auth views/forms, password hashing, sessions, CSRF, ORM, migrations, tests and admin. Version is locked. We did not implement cryptographic auth ourselves. |
| [WhiteNoise](https://whitenoise.readthedocs.io/) | Package static-file serving | **Direct dependency** serving collected, compressed assets in the single web process. |
| [IBM Plex](https://github.com/IBM/plex) | Official Sans and Mono WOFF2 files and [SIL OFL license](https://github.com/IBM/plex/blob/master/packages/plex-sans/LICENSE.txt) | Self-hosted website typography; the unmodified font files and license are included under `src/cinetra/site/static/site/fonts/`. |
| [Revideo](https://midrender.com/revideo/docs/api-reference/renderer/renderVideo) | Rendering API plus installed package sources to resolve Vite module duplication | **Direct dependency**, pinned 0.11.0. Trusted parameterized motion template. Uses MIT-declared packages. Telemetry disabled. |
| Manim Community / FFmpeg | Installed renderers and APIs | **Direct dependencies**, no custom frame-generation engine. |

## What we deliberately did not add

No Remotion, Sora, generative-video aggregator, paid auth service, stock API, narration or music service is wired in. Gemini and HF credentials remain unused. The website uses a small persistent SQLite queue and one worker because that is sufficient for one Lightning machine. Redis/Celery becomes useful when adding distributed workers; it is not a prerequisite for this working deployment.

## Research limits

The original notes' future licensing terms, universal free-credit amounts, provider pricing and shutdown dates were not all independently established. The operational model choices are grounded in this account's live API responses: Qwen coder returned 410; Nemotron code generation worked; Llama 3.2 90B vision timed out; 11B vision worked. Recheck those before changing providers. Account quotas are not guaranteed by documentation or by the mere presence of an API key.
