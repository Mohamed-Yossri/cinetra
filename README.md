<div align="center">

# Cinetra

### Turn a topic or script into a narrated educational video.

**Plan the scenes. Approve the storyboard. Render with code, images, voice and motion.**

[Open the website](https://mohamed-yossri.github.io/cinetra-link/) · [Watch the 90-second demo](examples/cinetra-explainer-demo.mp4) · [Read the architecture](docs/education-architecture.md)

</div>

![Cinetra website with its public SVM video demo](docs/images/website.png)

Cinetra is a **video compiler**. It writes or accepts a narration script, turns it into an approved scene plan, then renders each beat with the simplest suitable local tool. It does not ask a video model to generate every frame. The current product makes 16:9 English **fun explainers** and **educational videos** from one website, with sign-up, sign-in, private projects and downloadable results.

## See what it renders

The [SVM demo](examples/cinetra-explainer-demo.mp4) combines a locally generated still, four animated mathematical scenes and Revideo object motion. It includes [captions](examples/cinetra-explainer-demo.vtt), [image credits](examples/cinetra-explainer-demo-credits.txt) and [reference notes](examples/cinetra-explainer-demo-references.txt).

| Original illustration, moved by Revideo | Decision boundary, animated by Manim |
| :---: | :---: |
| ![Illustrated apples and oranges](docs/images/illustration.jpg) | ![Two classes and their separating boundary](docs/images/boundary.jpg) |
| **Feature-space explanation, animated by Manim** | **Moving process diagram, animated by Revideo** |
| ![Radial feature-space example](docs/images/feature-space.jpg) | ![Measurements flowing through a learned rule to a prediction](docs/images/process.jpg) |

These are frames from the actual 90.39-second, 1280×720, 30 fps export. The examples are illustrative; their diagrams and generated image are not experimental data.

## Pipeline

```mermaid
flowchart LR
    A["Topic or exact script"] --> B["Draft narration and visual plan"]
    B --> C["Review script, references, labels and routes"]
    C --> P["Check licensed images and preview scenes"]
    P --> D{"Approve storyboard once"}
    D --> E["Kokoro narration on CPU"]
    E --> F["Measure each beat's duration"]
    F --> G{"Approved visual route"}
    G -->|Math or data| H["Trusted Manim"]
    G -->|Objects and motion| I["Trusted Revideo"]
    G -->|Licensed image| J["Wikimedia Commons"]
    G -->|Original still| K["Local Z-Image on L4"]
    G -->|Custom mechanism| L["Isolated Manim code + bounded repair"]
    J --> I
    K --> I
    H --> M["Motion and media checks"]
    I --> M
    L --> M
    M --> N["FFmpeg compose + voice + music + captions"]
    N --> O["MP4 + captions + credits + manifest"]
```

New videos use automatic duration by default. Optional time targets guide scope without requiring filler. Writing runs in the background: outline, short draft or connected sections, editorial review, then visual batches. Completed steps survive interruptions. See [the writing workflow](docs/narrative-planning.md) for limits and research. Current exports remain bounded to roughly five minutes.

The storyboard is a versioned `LessonPlan`. It contains the **exact narration and visual recipe** for every beat, the style contract and any source notes. Licensed images can be checked and previewed before approval; approval checks all required images and the render reuses those exact downloaded files. Its approval hash is checked again before rendering; retries keep the same approved plan. Kokoro's measured speech length sets scene timing. A required visual that fails in a new plan stops the export instead of silently becoming a slide.

## Architecture

```mermaid
flowchart TB
    U["Browser: create, review, approve, download"] --> W["Django web app"]
    W <--> DB["SQLite: users, projects, approvals, quotas, queue"]
    DB <--> P["Planning worker: outline, sections, review, visuals"]
    P --> W
    DB <--> Q["Single render worker"]
    Q --> V["Kokoro voice + visual director"]
    V --> R["Manim / Revideo / Commons / local Z-Image"]
    R --> C["FFmpeg validation and composition"]
    C --> FS["Private job artifacts in data/"]
    FS --> W
```

The web process, planning worker and render worker run on the **same Lightning Studio**. Django handles authentication, sessions, CSRF and owner checks. SQLite keeps the queue and quota ledger across restarts. Generated Manim code runs inside bubblewrap without network access; Revideo executes a trusted template. The public [GitHub Pages link](https://mohamed-yossri.github.io/cinetra-link/) is a stable bookmark, while the Python app and all private video data stay on Lightning.

| Area | Current implementation |
| --- | --- |
| Script and storyboard | Authored wording is preserved; idea-only drafts and visual planning use capped NVIDIA NIM requests. A bounded Wikipedia lookup attaches excerpts for **human review**, not automatic fact checking. |
| Visuals | Trusted Manim math recipes, trusted Revideo motion, licensed Commons images and up to two locally generated still illustrations per plan. Custom Manim is isolated and has a hard repair/call limit. |
| Sound and finish | Kokoro ONNX narration on CPU, procedural background music, FFmpeg H.264/AAC export and SRT/VTT captions. |
| Delivery | One approval, durable job progress, retries, private MP4/ZIP downloads, complete image credits, reference notes and a render manifest. Completed lessons have a conversational tutor with saved history, in-place replies and measured scene replay links. |
| Cost boundary | No paid video provider or paid video fallback. NIM requests use limited API credits; Lightning compute and storage may still cost money. |

## Run it

On the existing Lightning Studio, the web app and worker are managed by `cinetra.service`. Check them with `systemctl status cinetra.service`. If a fresh Studio machine has lost the service, run `bash scripts/install-lightning-service.sh`; it also configures the persistent on-start recovery hook. To run the project in a development terminal, first stop that service so you do not create duplicate workers, then:

```bash
bash scripts/start-app.sh
# open http://localhost:8080
```

For a **fresh Linux host** with Python 3.11, `uv`, FFmpeg and the required system packages, install the pinned local runtimes first:

```bash
bash scripts/setup-revideo.sh
export PATH="$PWD/data/tools/node/bin:$PATH"
bash scripts/setup.sh
bash scripts/setup-education.sh
# Optional: only on a Lightning L4 with enough disk for the local still-image model
bash scripts/setup-illustrations.sh
bash scripts/start-app.sh
```

The optional illustration model is large, about 31 GB. Keep models, rendering and heavy tests on Lightning; a local laptop can be used for code editing. The app reads `NVIDIA_KEY` or `NVIDIA_NIM_API_KEY` from the environment for idea-only AI drafting. An authored script can use the local planning path without spending NIM credits.

To reproduce the mixed-renderer demo without NIM calls, inspect the printed storyboard before running the explicit approval command:

```bash
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark --approve
```

## Repository map

| Path | Purpose |
| --- | --- |
| [`src/cinetra/site/`](src/cinetra/site/) | Django website, auth, project lifecycle, queue worker and private downloads. |
| [`src/cinetra/education.py`](src/cinetra/education.py), [`visual_plan.py`](src/cinetra/visual_plan.py) | Versioned storyboard and executable per-beat visual contracts. |
| [`src/cinetra/visual_runtime.py`](src/cinetra/visual_runtime.py), [`concept_motion.py`](src/cinetra/concept_motion.py), [`lesson_revideo.py`](src/cinetra/lesson_revideo.py) | Scene routing, motion validation and deterministic renderers. |
| [`src/cinetra/education_media.py`](src/cinetra/education_media.py) | Audio-timed composition, captions, music, credits and manifest. |
| [`revideo/`](revideo/) | Trusted TypeScript animation template. |
| [`scripts/`](scripts/) | Setup, benchmark and Studio service commands. |
| [`docs/education-architecture.md`](docs/education-architecture.md), [`HANDOFF.md`](HANDOFF.md) | Detailed architecture and current continuation notes. |

Run validation with `.venv/bin/python -m pytest -q`, `.venv/bin/python manage.py test cinetra.site` and `.venv/bin/python manage.py check`. The verified mixed-renderer demo has six audio-timed scenes and zero visual fallbacks. Captions can use validated Kokoro phrase timing or an explicitly marked estimate; visual motion checks do not prove scientific accuracy or editorial quality.

There is no per-account video quota or project-count cap. The shared studio still has daily render, AI planning and tutor limits to protect its free-tier credits and compute. Projects can be removed from the dashboard or their detail page after rendering stops. English is the supported narration language. Arabic voice, captions and right-to-left layouts, generated transparent cutouts and learned music are future work. The [quality review](docs/quality-review.md) and [reuse assessment](docs/reuse-research.md) explain the current limits and component choices.
