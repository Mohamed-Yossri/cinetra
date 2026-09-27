<div align="center">

<img src="docs/images/cinetra-mark.svg" alt="Cinetra logo" width="104" height="104">

<h1>Cinetra</h1>

<h3>Ideas into motion.</h3>

<p>Turn a topic or script into a <strong>fun explainer or educational video</strong><br>
with narrated scenes, mathematical animation, motion graphics and images.</p>

<p>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.11 or newer"></a>
  <a href="https://www.djangoproject.com/"><img src="https://img.shields.io/badge/Django-5.2-285D49?logo=django&amp;logoColor=white" alt="Django 5.2"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&amp;logoColor=white" alt="TypeScript 5.8"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/Database-SQLite-426782?logo=sqlite&amp;logoColor=white" alt="Database: SQLite"></a>
</p>
<p>
  <a href="https://www.manim.community/"><img src="https://img.shields.io/badge/Animation-Manim-4B7F6C" alt="Animation with Manim"></a>
  <a href="https://github.com/redotvideo/revideo"><img src="https://img.shields.io/badge/Motion-Revideo-6759A6" alt="Motion graphics with Revideo"></a>
  <a href="https://github.com/thewh1teagle/kokoro-onnx"><img src="https://img.shields.io/badge/Voice-Kokoro-B26B3D" alt="Narration with Kokoro"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/Media-FFmpeg-497C38?logo=ffmpeg&amp;logoColor=white" alt="Media composition with FFmpeg"></a>
</p>
<p>
  <a href="https://build.nvidia.com/"><img src="https://img.shields.io/badge/AI-NVIDIA_NIM-567C16?logo=nvidia&amp;logoColor=white" alt="AI planning with NVIDIA NIM"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/Images-Z--Image--Turbo-87547B" alt="Local illustrations with Z-Image-Turbo"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/Inference-PyTorch-B2573C?logo=pytorch&amp;logoColor=white" alt="Local image inference with PyTorch"></a>
  <a href="#technology-stack"><img src="https://img.shields.io/badge/Hosting-Lightning_AI-7053A3" alt="Hosting on Lightning AI"></a>
</p>

<p><sub>Core technologies · <a href="#technology-stack">Full stack and responsibilities</a></sub></p>

<p><strong><a href="https://mohamed-yossri.github.io/cinetra-link/">Open Cinetra ↗</a></strong>
  &nbsp; · &nbsp; <a href="examples/cinetra-explainer-demo.mp4">Watch the 90-second demo</a>
  &nbsp; · &nbsp; <a href="docs/README.md">Documentation</a></p>

<p><sub>Plan the story. Review the scenes. Approve once.</sub></p>

</div>

---

<p align="center">
  <a href="#what-you-can-make">Features</a> ·
  <a href="#see-it-in-action">Demo</a> ·
  <a href="#pipeline">Pipeline</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#technology-stack">Tech stack</a> ·
  <a href="#run-it">Setup</a> ·
  <a href="#current-scope">Current scope</a> ·
  <a href="#repository-map">Repository map</a>
</p>

[![Cinetra website with its public SVM video demo](docs/images/website.png)](https://mohamed-yossri.github.io/cinetra-link/)

Cinetra is a **video compiler**: it turns an idea or your own narration into a storyboard, then renders the approved scenes with code, images, voice and motion. The website brings writing, review, rendering and downloads into one private project workspace.

## What you can make

| Feature | What it does |
| --- | --- |
| **Two storytelling modes** | Fun explainers use a lively, curiosity-led script; educational videos explain a topic step by step. Both share audience, depth, duration and voice controls. |
| **A visual route for each scene** | Manim handles mathematical animation; Revideo handles object motion and diagrams. Licensed photographs and local AI illustrations provide imagery where appropriate. |
| **Scope before duration** | Automatic length follows the topic. Optional time targets or budgets guide the outline without requiring filler; longer drafts are written in connected sections. |
| **One storyboard approval** | Review the narration, source notes, labels and visual routes before rendering. Retries keep the exact approved plan. |
| **A complete video package** | Download the MP4, SRT/VTT captions, image credits, reference notes and render manifest. Speech sets scene timing, with a closing pause and fade. |
| **A follow-up tutor** | Ask about a completed video in a saved conversation, with in-place replies and links to replay relevant scenes. |
| **Your video library** | Find projects by title, filter and sort them, and recognize completed videos by real frame thumbnails. |
| **Chapters and transcript** | Jump to measured scene starts, search the approved narration and follow the current scene while watching. |
| **Saved unfinished ideas** | The creation form saves to your account and restores on another device. Revision checks protect a newer draft from being overwritten by an older tab. |

## See it in action

The [SVM demo](examples/cinetra-explainer-demo.mp4) combines a locally generated still, four animated mathematical scenes and Revideo object motion. It includes [captions](examples/cinetra-explainer-demo.vtt), [image credits](examples/cinetra-explainer-demo-credits.txt) and [reference notes](examples/cinetra-explainer-demo-references.txt).

| Original illustration, moved by Revideo | Decision boundary, animated by Manim |
| :---: | :---: |
| ![Illustrated apples and oranges](docs/images/illustration.jpg) | ![Two classes and their separating boundary](docs/images/boundary.jpg) |
| **Feature-space explanation, animated by Manim** | **Moving process diagram, animated by Revideo** |
| ![Radial feature-space example](docs/images/feature-space.jpg) | ![Measurements flowing through a learned rule to a prediction](docs/images/process.jpg) |

These are frames from the actual 90.39-second, 1280×720, 30 fps export. The examples are illustrative; their diagrams and generated image are not experimental data.

## How it works

**1. Describe → 2. Review → 3. Approve → 4. Watch and download.**

Writing runs in the background: outline, short draft or connected sections, editorial review, then visual batches. Completed steps survive interruptions. See [the writing workflow](docs/narrative-planning.md) for limits and research.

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

Read the [architecture and contracts](docs/education-architecture.md) for renderer behavior, timing, isolation and recovery.

## Technology stack

The badges highlight the main technologies. The implementation also includes the model runtimes, media tools, data sources and supporting libraries below.

| Layer | Technologies | Role in Cinetra |
| --- | --- | --- |
| Website | Python 3.11+, Django 5.2, Django templates, HTML, CSS, JavaScript | Accounts, project workspace, storyboard review, video player and tutor chat. |
| Persistence and workers | SQLite, Django ORM, custom `planning_worker` and `render_worker` commands | Store projects, approvals, conversations, quota ledgers and resumable work on one Studio. |
| AI planning and tutoring | NVIDIA NIM, OpenAI Python SDK as its API client | Outline, narration, editorial review, visual planning, tutor answers and bounded custom Manim generation. The configured default is **Nemotron 3 Super 120B A12B**. |
| Vision review | NVIDIA NIM; **Llama 3.2 11B Vision Instruct** default | Bounded frame review in the custom generated-Manim path; conditional on that route. |
| Mathematical animation | Manim Community 0.19, Cairo, Pango | Render mathematical mechanisms, plots and labeled diagrams. |
| Motion graphics | Revideo 0.11, TypeScript 5.8, Node.js 22, Vite | Execute trusted scene templates for object motion, processes, comparisons and animated images. |
| Narration | Kokoro ONNX, ONNX Runtime, SoundFile | Synthesize speech locally on CPU and measure the actual audio used to time scenes. |
| Local illustrations | Z-Image-Turbo, PyTorch with CUDA, Diffusers, Transformers, Accelerate, Safetensors, Hugging Face Hub | Generate still artwork on the L4 in a separate environment; pinned weights are cached locally. Installed on the current Studio, optional on a fresh host. |
| Media and music | FFmpeg, ffprobe, NumPy, SoundFile | Inspect and compose clips, mix narration with procedural instrumental music, and encode the final H.264/AAC video. |
| Images and references | Wikimedia Commons, English Wikipedia | Retrieve licensed image assets with credits and bounded reference excerpts for review. |
| Validation and utilities | Pydantic, Pillow, NumPy, psutil | Validate storyboard contracts, inspect images/frames, measure motion and manage render processes. |
| Serving and isolation | Gunicorn, WhiteNoise, bubblewrap, systemd | Serve Django/static assets, isolate generated Manim without network access, and supervise the web and worker processes. |
| Hosting | Lightning AI Studio, NVIDIA L4; GitHub Pages | Run the app and render workloads on Lightning. GitHub Pages provides the stable launcher link. |
| Development | uv, npm, pytest, Django test runner, TypeScript compiler | Install environments and validate Python, website and animation-template changes. |

Dependency versions are recorded in [`pyproject.toml`](pyproject.toml), [`requirements.lock`](requirements.lock) and [`revideo/package-lock.json`](revideo/package-lock.json). The separate illustration environment is pinned in [`setup-illustrations.sh`](scripts/setup-illustrations.sh); configurable NIM model defaults live in [`nim.py`](src/cinetra/nim.py).

## Run it

### Existing Lightning Studio

The web app, planning worker and render worker are managed by `cinetra.service`. Check them with `systemctl status cinetra.service`. If a fresh Studio machine has lost the service, run `bash scripts/install-lightning-service.sh`; it also configures the persistent on-start recovery hook. To run the project in a development terminal, first stop that service so you do not create duplicate workers, then:

```bash
bash scripts/start-app.sh
# open http://localhost:8080
```

### Fresh Linux host

Use an x86_64 Linux host with Python 3.11, `uv` and permission to install system packages. Run these commands from the repository root; the setup scripts install FFmpeg, render dependencies and the local runtimes:

```bash
bash scripts/setup-revideo.sh
export PATH="$PWD/data/tools/node/bin:$PATH"
bash scripts/setup.sh
bash scripts/setup-education.sh
# Optional: only on a Lightning L4 with enough disk for the local still-image model
bash scripts/setup-illustrations.sh
bash scripts/start-app.sh
```

The optional illustration model is large, about 31 GB. Keep models, rendering and heavy tests on Lightning; a local laptop can be used for code editing. The app reads `NVIDIA_KEY` or `NVIDIA_NIM_API_KEY` from the environment for AI drafting and visual planning. A supplied script with supported deterministic visuals can use the local planning path without NIM calls.

### Reproduce the demo

To reproduce the mixed-renderer demo without NIM calls, inspect the printed storyboard before running the explicit approval command:

```bash
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark
.venv/bin/python scripts/render-visual-benchmark.py --output data/visual-benchmark --approve
```

## Current scope

| Area | Supported today / boundary |
| --- | --- |
| Format and language | 16:9 English video. Arabic voice, pronunciation, captions and right-to-left layouts are not validated yet. |
| Length | Roughly five-minute capacity: up to 800 narration words and 36 scenes; AI drafts use a 780-word ceiling. Duration targets are approximate. 10–20-minute exports are future work. |
| Visuals | Code-driven animation, licensed images and up to two local AI still illustrations per plan. Still images are animated by Revideo. Generative video and generated transparent cutouts are not installed capabilities. |
| Audio | Local Kokoro narration and procedural instrumental music. Learned music is future work. |
| Cost and availability | No paid video provider or paid fallback. NVIDIA NIM uses limited API credits; Lightning compute and storage may cost money. The website depends on the Studio being available. |
| Shared capacity | No per-account video quota or project-count cap. Shared daily planning, render and tutor limits protect the Studio's credits and compute. Rendering is queued on one machine. |
| Review | AI scripts, tutor answers and references need human judgment. Motion checks do not establish factual accuracy; captions can use explicitly marked timing estimates. |

The demo above has six audio-timed scenes and zero visual fallbacks. That is evidence for this export, not a guarantee for every topic. See the [quality review](docs/quality-review.md) for measurements and the [reuse assessment](docs/reuse-research.md) for component choices.

## Repository map

| Path | Purpose |
| --- | --- |
| [`src/cinetra/site/`](src/cinetra/site/) | Django website, auth, project lifecycle, queue worker and private downloads. |
| [`src/cinetra/narrative.py`](src/cinetra/narrative.py) | Resumable outlines, connected script sections and editorial review. |
| [`src/cinetra/education.py`](src/cinetra/education.py), [`visual_plan.py`](src/cinetra/visual_plan.py) | Versioned storyboard and executable per-beat visual contracts. |
| [`src/cinetra/visual_runtime.py`](src/cinetra/visual_runtime.py), [`concept_motion.py`](src/cinetra/concept_motion.py), [`lesson_revideo.py`](src/cinetra/lesson_revideo.py) | Scene routing, motion validation and deterministic renderers. |
| [`src/cinetra/education_media.py`](src/cinetra/education_media.py) | Audio-timed composition, captions, music, credits and manifest. |
| [`src/cinetra/tutor.py`](src/cinetra/tutor.py) | Video-grounded conversation and measured scene markers. |
| [`revideo/`](revideo/) | Trusted TypeScript animation template. |
| [`scripts/`](scripts/) | Setup, benchmark and Studio service commands. |
| [`tests/`](tests/), [`src/cinetra/site/tests.py`](src/cinetra/site/tests.py) | Pipeline and website validation; focused website suites also live in `site/test_*.py`. |
| [`docs/`](docs/README.md), [`examples/`](examples/) | Technical guides, quality evidence and the public demo package. |
| [`AGENTS.md`](AGENTS.md), [`HANDOFF.md`](HANDOFF.md) | Repository rules and dated maintenance history. |

For development, read [AGENTS.md](AGENTS.md) and the latest [handoff](HANDOFF.md), then run the checks relevant to your change on Lightning:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python manage.py test cinetra.site
.venv/bin/python manage.py check
```
