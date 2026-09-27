# Scope and duration

Automatic duration is the default. It asks what the chosen audience should learn and selects enough explanation to achieve that goal, within the current roughly five-minute capacity. Aim and budget modes accept approximate preferences of 60, 150 or 270 seconds. Aim can finish early when extra material would be filler; budget omits optional detail and uses a conservative word allowance. Neither option guarantees an exact measured runtime. Supplied narration is never rewritten to meet these preferences, and the review warns when its estimated time exceeds them.

This replaces the assumption that every topic needs a minimum word count. The legacy synchronous endpoint is retained only for forms opened before the redesign; new forms always submit `duration_mode` and enqueue background planning. Version-4 plans hash the preference together with the exact script and visual recipes. Versions 1–3 exclude the new absent fields and retain their previous hashes.

## Writing workflow

1. Save the brief and a shared planning reservation; redirect immediately to progress. No provider request runs in the new form's HTTP request.
2. Retrieve bounded source excerpts and save them once. They remain material for review, not automated fact checking.
3. Produce a validated outline: learning goal, scope rationale and one to four sections with distinct purposes, points and approximate allocations. There is a ceiling and no minimum total to fill.
4. Draft short outlines in one request, requiring a separate returned part for every outline section so the writer cannot silently stop after the introduction. Larger outlines use one request per section, carrying the entire outline, prior continuity summaries, the last 80 words, relevant references and the remaining budget. Validate complete sentences, bounded output and obvious exact repetition. Save each accepted section. A malformed or incomplete candidate is saved before a bounded correction, so an interruption does not discard it.
5. Review the assembled script for outline coverage, repetition, transitions, missing prerequisites, misleading simplifications and unsupported claims. Allow up to two bounded section replacements, validate their indices and the combined result, and preserve authored narration without this rewriting stage. This review remains fallible; structural coverage checks alone cannot prove that every point is correctly explained.
6. Plan up to 12 visual beats per request. Check illustration/generated/kinetic budgets over the whole prefix, rather than resetting limits at each batch. A targeted repair may fill missing recipes; unresolved required visuals stop planning with saved narration available.
7. Publish an unapproved draft. The user reviews the scope, script and scenes once. Existing image preflight and render ownership/hash checks still apply.

`narrative.py` contains the workflow without Django dependencies. The website injects checkpoint persistence and request accounting. `planning_worker` is a separate single-worker process with its own lock, so narration planning does not wait behind a long render. An interrupted worker requeues its current draft; successful steps remain saved. Failed jobs can resume within three user attempts and the original 12-request budget, or reuse an editable copy of the saved script. No retry touches an approved plan.

`PlanningCall` records each attempt before network access, including failed requests, with a non-cascading job UUID. A process crash or project deletion cannot refund spent calls. The default daily cap is 80 attempts (`CINETRA_PLANNING_REQUEST_LIMIT`), and the existing 20-project shared planning cap remains. Each worker execution has a 360-second model deadline and each HTTP attempt a 30-second timeout; retries resume checkpoints instead of restarting the full workflow. The renderer retains its own existing limits.

JSON syntax errors receive one correction request per execution of that step, sharing the same overall allowance. The original malformed response is kept privately for recovery and never placed in logs or the interface. No unsupported provider-specific structured-output flag is assumed. Schema checks still run after syntax recovery.

## Research and choices

[Anthropic's workflow guidance](https://www.anthropic.com/engineering/building-effective-agents) describes outline/evaluation/writing as a prompt chain and recommends adding complexity where it helps. Cinetra uses explicit saved stages, without adding a general agent framework or an autonomous loop.

[Re3](https://aclanthology.org/2022.emnlp-main.296/) supplies a useful precedent for a global plan, contextual passage generation and revision. [DOC](https://aclanthology.org/2023.acl-long.190/) emphasizes detailed hierarchical outlines and adherence during drafting. Their evaluations concern story generation; they do not establish factual accuracy or video quality for Cinetra. We adapt the workflow ideas and test the actual output rather than claiming those results transfer automatically. No third-party code from these projects is copied.

## Current limits and longer videos

The website still supports at most 800 narration words and 36 visual beats; AI drafts use a 780-word ceiling. The writing architecture no longer requires a long script to fit one output response, but this release does not advertise 10–20-minute exports. Enabling them also requires measured planning/render budgets, larger validated section/beat contracts, chapter-aware review, and evidence that long exports remain coherent and finish reliably on the existing machine. Rendering speed has not been improved by moving planning into the background.

Editorial review is model-assisted, not a truth guarantee. Exact repetition checks catch repeated sentences, not every paraphrase or weak argument. Duration estimates vary with vocabulary, pronunciation and voice. Learned music, Arabic narration and generative video remain outside this change.
