# Decision Log (ADRs)

Lightweight [Architecture Decision Records](https://adr.github.io/). Each entry is the **memory of *why*** —
newest at the bottom. Status: `Proposed` · `Accepted` · `Superseded`.

> When you make a real decision, append an ADR here. Don't rewrite history; supersede instead.

---

## ADR-0001 — Pivot to source-attribution plagiarism detection
**Status:** Accepted (2026-08-21)
**Context:** PRISM was built as a stylometric *authorship* tool. The owner clarified the real goal:
find plagiarism in a paper — *what* is copied, *where* it is, and *from which source*. Internal
audits also show the authorship engine is near-noise (boundary F1 ≈ 0.40; features add ~+0.02 over a
generic embedding that tracks topic, not authorship).
**Decision:** Make **source-attribution plagiarism detection** the product core. Authorship/"how many
authors" is no longer the spine.
**Consequences:** New matching-centric pipeline; new report (highlighted passages + linked sources +
overall %); repositioning away from "integrity verdict."

## ADR-0002 — Retire the stylometry/authorship-clustering engine as the spine
**Status:** Accepted (2026-08-21)
**Context:** Source-matching compares *every* passage against a corpus regardless of writing style.
An authorship pre-filter adds nothing, and (being near-noise) would *hurt recall* — it'd skip
plagiarism that matches the student's own style.
**Decision:** Drop authorship clustering + the integrity verdict. **Salvage:** PDF parsing/segmentation;
**repurpose `burstiness` → the AI-text signal**; keep **citation forensics** as a bonus panel.
**Consequences:** HDBSCAN/clustering removed from the product path; existing dead "v3" clustering
modules become deletable (see PROJECT_BRIEF §7.2).

## ADR-0003 — Corpora = user-uploaded references + open-access academic DBs
**Status:** Accepted (2026-08-21)
**Context:** "Attribute to a source" requires something to compare against. Options weighed: open web
(needs paid index), private repo (needs storage), academic DBs (free APIs), user uploads (local).
**Decision:** Support **(a) user-uploaded reference set** (local, deterministic, full-text) and
**(b) open-access academic DBs** (OpenAlex, Semantic Scholar, arXiv, Crossref). Defer open-web and
private-repo corpora.
**Consequences:** Verbatim matching is most reliable against user uploads (full text); academic-DB
matching leans on abstracts + OA text (semantic/paraphrase). Drives the phasing.

## ADR-0004 — Primary user = student self-check (non-accusatory)
**Status:** Accepted (2026-08-21)
**Context:** Accusation tools that emit verdicts on a weak signal cause real harm (false positives on
ESL/technical writers; litigation; university bans).
**Decision:** First user is the **author self-checking their own draft**. Framing is a
**non-accusatory "originality report"** — no verdicts, calibrated + abstaining.
**Consequences:** UI/report language avoids "plagiarised/guilty"; sidesteps FERPA / EU AI Act
high-risk decisioning; simplifies compliance for the MVP.

## ADR-0005 — Detection scope = verbatim + paraphrase + translated + AI-generated
**Status:** Accepted (2026-08-21)
**Context:** Owner wants all four kinds caught.
**Decision:** Target all four. Methods: verbatim → n-gram fingerprinting; paraphrase → local
sentence embeddings; translated → multilingual embeddings; AI-generated → separate calibrated,
hedged classifier (never a verdict).
**Consequences:** Adds a `sentence-transformers` dependency (local MiniLM + multilingual MiniLM).
Sequenced across phases (see ROADMAP).

## ADR-0006 — Phase 1 build order
**Status:** Accepted (2026-08-21)
**Context:** Two viable starting points for the MVP.
**Options:** (A) **user-uploaded references first** — fully offline, deterministic, reliable verbatim +
span highlighting; (B) **academic-DB search first** — works without user-supplied sources but matches
mostly against abstracts.
**Decision:** (A) references-first. Shipped: `plagiarism_matcher` + `POST /api/check` + the new checker UI.
**Consequences:** Built the reusable matcher/segmentation/report-UI core; Phase 2 (academic DBs) now
plugs a second corpus into the same matcher. `sentence-transformers` added as a dependency.

## ADR-0007 — Reuse local MiniLM (paraphrase-multilingual) for paraphrase matching
**Status:** Accepted (2026-08-21)
**Context:** Paraphrase detection needs semantic similarity offline; a multilingual model also sets up
Phase 3 (translated).
**Decision:** Reuse `services/local_embeddings.py` (`paraphrase-multilingual-MiniLM-L12-v2`, 384-dim).
Paraphrase threshold **0.75** (empirically: true paraphrase ≈ 0.81 vs unrelated ≈ 0.06–0.16).
**Consequences:** Adds torch/sentence-transformers (~heavy). Matcher degrades to verbatim-only if the
model can't load, so the feature never hard-fails.

## ADR-0008 — OpenAlex as the Phase 2 academic corpus
**Status:** Accepted (2026-08-21)
**Context:** Probed the free academic APIs: OpenAlex 200, Crossref 200, arXiv 301 (redirect),
Semantic Scholar 429 (needs a key). Need abstracts + metadata to generate candidate sources.
**Decision:** Use **OpenAlex** first — free, no key, returns abstracts (inverted index) + URLs inline.
Retrieval is opt-in (`use_academic`), synchronous with timeouts, and degrades to a warning on failure.
**Consequences:** Academic matches are mostly semantic/paraphrase against **abstracts** (not full text).
Crossref/arXiv are easy follow-ups; the request-path network call should move to a worker in Phase 2b.

## ADR-0009 — Translated detection via language-pair re-classification (not a new matcher)
**Status:** Accepted (2026-08-21)
**Context:** The paraphrase model (`paraphrase-multilingual-MiniLM`) already scores true translations very
high (measured EN↔FR ≈ 0.94; unrelated ≈ 0.09). So translated plagiarism is already *found* — it just
needs to be *labelled*.
**Decision:** Detect the language of each matched passage + source sentence with **langdetect** (seeded
for determinism); if they differ, re-classify the paraphrase match as `translated` and surface the
language pair. No separate cross-lingual matcher.
**Consequences:** Adds a tiny `langdetect` dependency; degrades to "paraphrase" if it's unavailable or the
text is too short to identify. AI-generated-text detection (the 4th type) is deliberately deferred until
it can be shipped calibrated + hedged (a naive detector would undermine trust).

## ADR-0010 — Honesty & safety pass (README de-hype, security baseline, dead-code removal)
**Status:** Accepted (2026-08-21)
**Context:** With the checker now a real product, the analysis's "NOW" items became worth doing: the legacy
README overclaimed ("100% accuracy / zero FP / prosecutable"), `/api/check` had `CORS *`+credentials and no
paper size cap, and ~1000 LOC of dead "v3" modules invited confusion.
**Decision:** (1) De-hype the legacy README (remove false claims; relabel the N=2 benchmark; add a pivot
banner) — do **not** rewrite it fully; it's legacy. (2) Security baseline on the current product: explicit
CORS allow-list via `PRISM_ALLOWED_ORIGINS`; a 20 MB upload cap enforced in `_read_pdf_bytes` (covers all
read endpoints) + `/api/upload`; generic client errors for `/api/check` + `/api/upload`. (3) Delete the 8
dead modules (verified unreferenced by grep + a read-only audit agent).
**Consequences:** Auth/rate-limiting and moving OpenAlex off the request path remain for a multi-user
deployment; raw `str(e)` in the *legacy* endpoints is a noted follow-up. All eval/smoke/E2E stayed green.

## ADR-0011 — Async job model for `/api/check` (in-process worker, not Redis)
**Status:** Accepted (2026-08-21)
**Context:** OpenAlex search ran synchronously on the request path (30–120s worst case, races the proxy
timeout). It needed to move off the request path — but this is a single-process, self-check tool, so
standing up Redis + Celery/RQ is overkill right now.
**Decision:** `POST /api/check` validates + reads uploads synchronously (fast-fail 400/413), then submits
the heavy work (parse → gather sources → OpenAlex → match) to a **bounded in-process `ThreadPoolExecutor`
(4 workers)** and returns **`202 + job_id`**. **`GET /api/check/{job_id}`** polls status/result. In-memory
job store (bounded ~200) + **content-hash result cache** (idempotent re-submits). Made the embedding
singleton thread-safe (double-checked locking) since matching now runs in worker threads.
**Consequences:** No external dependency; fully testable (TestClient submit→poll); network off the request
path. Jobs don't survive restart and aren't shared across processes — switch to **Redis + a real queue**
(RQ/arq/Celery) to scale to multiple workers/instances. Per-provider circuit breakers remain a TODO.

## ADR-0012 — Academic corpora: OpenAlex + arXiv; Crossref dropped
**Status:** Accepted (2026-08-21)
**Context:** To match against academic literature we need candidate documents that carry **abstract text**
(the matcher compares text). Probed the free providers: OpenAlex (abstracts via inverted index ✅),
arXiv (full summaries ✅), Crossref (200 OK but **0/5 records had abstracts** — publishers rarely deposit
them), Semantic Scholar (429 without a key).
**Decision:** Use **OpenAlex + arXiv**, run **concurrently** in `academic_corpus.search()` (a small
`ThreadPoolExecutor`), merge + de-duplicate by normalised title (prefer the longer abstract). **Do not**
add Crossref as a content corpus — it yields almost no matchable text; it stays a candidate for a future
metadata/verification feature. Semantic Scholar deferred (needs a key).
**Consequences:** Broader coverage (arXiv is strong for CS/ML). arXiv is slower per call, so it's capped to
the first 4 queries. Each provider degrades to a warning independently; the search never raises.

## ADR-0013 — Expanded eval set + paraphrase threshold recalibration 0.75 → 0.66
**Status:** Accepted (2026-08-21)
**Context:** The original eval (12 cases) passed but was small and hid failure modes. Expanded to **32
labelled cases** in `scripts/eval_data.json`: positives tagged by **type × difficulty** and negatives by
**stratum** (same-topic, boilerplate, **ESL**, shared-terminology, unrelated), with per-group recall and
**per-stratum FPR** reporting + gates. The richer eval revealed the matcher missed **all** medium/hard
paraphrases at threshold 0.75 while having **zero** false positives (huge headroom).
**Decision:** A threshold sweep over the benchmark found **0.66** is the best operating point — recall
0.65 → 0.765, FPR still **0.00 on every stratum** (at ≤0.64 a negative begins to flag). Recalibrated the
default paraphrase threshold **0.75 → 0.66** (supersedes the value in ADR-0007). Gates: overall recall ≥ 0.70,
FPR ≤ 0.15, and per-stratum FPR ≤ 0.34.
**Consequences:** Better paraphrase recall at no measured false-positive cost on the benchmark. Hard
paraphrases (heavy rewrites) are still missed — surfaced honestly in the report; addressing them needs
better features / sliding windows, not a lower threshold (which would start flagging originals). Note the
benchmark is synthetic/self-authored — a real held-out corpus remains a later step.

## ADR-0014 — Product direction: honest "publication-readiness / integrity coach" (+ hard ethical boundary)
**Status:** Accepted (2026-08-21)
**Context:** Owner goal = a real product people pay for. Target user = an **author preparing a manuscript for
IEEE / arXiv / a journal** (all disciplines; ESL/early-career especially). The job: before submitting, know
the **AI %**, the **similarity/plagiarism** and **where from**, and **fix each issue** so the paper clears the
publisher's integrity gate (iThenticate/Crossref Similarity + AI checks) and gets published. Model = freemium.
**Decision:** Build the **honest integrity coach → publication-ready** product:
detect (plagiarism + attribution + a calibrated AI-risk signal) → **triage each flag by remediation type**
(un-quoted quotation, missing citation, common-phrase/boilerplate, self-plagiarism, too-close paraphrase,
AI-heavy) → **coach the honest fix** (quote+cite, add reference, disclose self-reuse/AI use per journal
policy, or rewrite from the author's own understanding with the source shown) → an "estimated submission
risk" report + re-check. Corpus phased (uploads + arXiv/OpenAlex now; paid web layer later). It reduces
risk and mirrors the gate — it does **not** promise a guaranteed pass (their tools are proprietary).
**HARD BOUNDARY (non-negotiable):** we will **NOT** build detection-evasion features — no auto-rewriting
copied text to lower a similarity score, and no "AI humanizer" to defeat AI detectors. Their purpose is to
deceive a publisher's integrity check = facilitating academic misconduct; it also destroys the honest brand
and is legally/commercially toxic. Rewriting is only ever offered as author‑driven, source‑visible,
own‑understanding revision — never as one‑click "beat the detector."
**Consequences:** The coach achieves the legitimate goal (papers pass because they become genuinely clean).
Requires a new **AI‑risk module** (calibrated + hedged) and a **flag‑triage + coaching** layer on top of the
existing matcher. Supersedes the narrower "student self‑check" framing (ADR‑0004) — same ethics, wider user.

## ADR-0015 — Invest in the core ML (real benchmark + best pretrained + re-architecture), timeboxed to ~3 months
**Status:** Accepted (2026-08-21)
**Context:** The honesty check exposed that the "detection moat" is unproven — the P=1.00/FPR=0.00 number is
from a **32-case benchmark I self-authored** (synthetic, self-graded), and recall on hard paraphrases is 0/3.
So the plan cannot be "wrap a coaching layer on the existing matcher"; detection quality must be genuinely
built and honestly measured. Owner chose: **keep ~3 months** (timeboxed), **best pretrained models + real
benchmark + better retrieval (NO custom training)**, **build the AI detector now but gate it on honesty**, and
**re-architect into a real ML pipeline**.
**Decision:**
1. **Real benchmark first** — validate the ACTUAL pipeline on THIRD-PARTY labelled data (PAN plagiarism
   corpora + assembled real paper pairs; public human-vs-AI sets like RAID/HC3/M4 for the AI detector). This
   replaces the self-graded eval as the source of truth; report precision/recall/**FPR per stratum incl. ESL**.
2. **Detection lift, no training** — upgrade the bi-encoder (e.g. `bge-base`/`gte-base`/`all-mpnet` via ONNX)
   + add a **cross-encoder reranker** on top candidates to catch hard paraphrases; expand retrieval/corpus
   (OpenAlex + arXiv + Semantic Scholar + OA full-text via Unpaywall/PMC). Re-measure on the real benchmark.
3. **AI detector now, honesty-gated** — a calibrated Low/Elevated/High + hard **Inconclusive** signal from
   perplexity (small LM) + burstiness + an open pretrained detector, fused + calibrated; **ship only if it
   clears a strict ESL-false-positive bar** on real ESL human text, else fall back to disclosure-coach only.
   OpenAI is never the detector.
4. **Re-architect** into clean pluggable stages: `parse → retrieve → match → rerank → ai_risk → triage →
   coach → report`, with a first-class **eval/model harness** and a `models/` cache/version layer.
**Consequences:** Front-loads ML + benchmark + refactor; compresses the SaaS plumbing (Supabase/Razorpay are
fast). Slightly heavier models mean we likely **keep PyTorch** for the cross-encoder/AI models and size up to a
~8GB VPS (~€8/mo) rather than the "drop torch, €5 box" move — still bootstrap-cheap. Aggressive for one person
in 3 months; "strong-enough" = ship what clears the honesty bar, defer the rest (web-corpus, batch). Revises
[`LAUNCH_PLAN.md`](LAUNCH_PLAN.md) accordingly.

## ADR-0016 — Core-ML specifics: pretrained-first + selective fine-tune, plagiarism-first, free-GPU, public datasets, NO PAN
**Status:** Accepted (2026-08-30) — **amends ADR-0015** (owner Q&A).
**Context:** ADR-0015 said "no custom training." Owner reopened that and gave concrete direction on model, data,
compute, and focus. Also: the on-disk `research/datasets/pan/` (14,473 docs) is **PAN 2023 *style-change /
multi-author* data** (labels: `is_multi_author / num_authors / boundaries`) — the *authorship* task we pivoted
away from. It has **no document→source pairs and no plagiarism spans**, so it cannot benchmark or train the
source-attribution matcher. Owner also directed: **do not use PAN at all** as our dataset.
**Decision (4 answers):**
1. **Training posture = pretrained-first, fine-tune selectively.** Use the best off-the-shelf models now
   (amends 0015's "no training"). The **only** sanctioned fine-tune candidate for v1 is the **paraphrase
   cross-encoder reranker**, and it ships **only if it beats the pretrained cross-encoder on our real eval**.
   No from-scratch training. The AI detector's trainable head is deferred (it's phase-2 focus, see #2).
2. **Focus = plagiarism / source-matching FIRST.** All model effort → retrieval (bi-encoder) → paraphrase
   similarity → **cross-encoder rerank**. The **AI-text detector is deferred** behind this (still honesty-gated
   per ADR-0015 when it comes).
3. **Compute = free cloud GPU (Colab/Kaggle).** Any fine-tune is a small/LoRA notebook job on a T4/P100;
   **inference stays CPU (ONNX)** on the VPS. No paid GPU, no local GPU assumed.
4. **Data = ready-made public datasets ONLY** (owner did **not** opt into build-our-own-from-papers, and did
   **not** require per-item approval). For plagiarism/paraphrase: **PAWS, MRPC, STS-B, QQP** (+ **PAWS-X** for
   multilingual/translated). These double as the **real third-party eval**, replacing **both** PAN *and* the
   self-authored 32-case set as the source of truth. (Human-vs-AI sets RAID/HC3/M4 are reserved for the later
   AI-detector phase.) License-clear only; **no PAN**.
**Consequences:** W2's benchmark = a loader over public paraphrase sets (not PAN). "Detection lift" (ADR-0015
§2) is now *pretrained bi-encoder + a cross-encoder that may be lightly fine-tuned on PAWS/MRPC*. The moat stays
the **product/coach + honesty**, with a modest ML edge from a tuned reranker if it earns its place on the eval.
Keeps everything bootstrap-cheap (free GPU, CPU inference). Revises [`LAUNCH_PLAN.md`](LAUNCH_PLAN.md) §3/§5/§9.

## ADR-0017 — Confidence band ("review" vs "confident") + synthetic set demoted to a smoke test
**Status:** Accepted (2026-08-31) — owner Q&A, following the W2-W4b measurements.
**Context:** Measuring the matcher's paraphrase pillar on four *public* datasets (STS-B 1221, MRPC 408,
QQP 3000, PAWS 2000) produced two findings that change how we report and how we gate:
1. **The live threshold 0.66 is too low.** It was fitted to the self-authored 32-case set. On real
   same-topic-but-independently-written negatives — our actual ESL / boilerplate / shared-terminology risk —
   FPR at 0.66 is **0.234 (STS-B) / 0.451 (QQP) / 0.643 (MRPC)**. At ~0.78-0.82 it roughly halves
   (STS-B 0.097@0.78, 0.063@0.82) for ~10-15pp recall. The **separation gap** (mean positive − mean negative)
   confirms the model itself is fine where the task is well posed: STS-B **0.460**, QQP 0.303, MRPC 0.141.
2. **The synthetic 32-case set is not a quality instrument.** Its FPR is **0.000 at every threshold 0.66-0.82**
   — its negatives never approach the decision boundary — so its "precision 1.00 / FPR 0.00" is an artifact of
   easy negatives. Raising the threshold on it only *loses* recall (0.765 → 0.647) while its FPR signal stays flat.
   (Separately, **PAWS's gap is 0.007** — mean pos 0.981 vs neg 0.974 — so no threshold can ever separate it;
   that is a representational limit of bi-encoders on word-order/role swaps, and PAWS is also partly
   *task-mismatched* for us: its pairs always share an origin, so it tests semantic equivalence, whereas
   plagiarism asks about **derivation**. STS-B/QQP/MRPC are the product-relevant sets.)
**Decision:**
1. **Ship an explicit inconclusive band instead of moving one cutoff.** `paraphrase_threshold=0.66` becomes the
   *reporting floor*; new `confident_threshold=0.78` is the *confidence* cutoff. Every match carries
   `confidence: "confident" | "review"`, and `overall` gains `confident_pct` / `review_pct` / `review_count`.
   Verbatim is always `confident`. This is **additive**: nothing previously detected is dropped, borderline
   semantic hits are simply labelled honestly. It implements the standing guardrail — *"prefer a triage band +
   an explicit inconclusive state over a false clean"* — and avoids presenting a 0.70-cosine hit as a confirmed copy.
2. **Demote `scripts/eval_matcher.py` to a smoke test.** It stays in CI as a fast, offline, download-free
   tripwire ("does the matcher still run and still catch obvious copies?"), with loosened gates
   (MIN_RECALL 0.70 → 0.55) and a banner saying its FPR is uninformative. **The quality gate is
   `python -m eval.run_pairs`** over the public datasets.
**Consequences:** The UI/report should render the review band distinctly (not as confirmed plagiarism) — a
frontend follow-up. `similarity_pct` keeps its old meaning (all matches) for API compatibility; consumers that
want the strict number use `confident_pct`. **Caveat carried forward:** these are *pairwise* calibrations, but the
matcher takes a **max over many source sentences**, which biases the top score upward (multiple comparisons), so
0.78 is a **lower bound** for production — revisit after the cross-encoder rerank lands.

## ADR-0018 — Delete the legacy stylometric authorship engine
**Status:** Accepted (2026-09-06)
**Context:** After the pivot (ADR-0001/0002) the authorship engine — spaCy stylometry → HDBSCAN clustering →
GPT reasoning → citation forensics → source tracer → report generator, seven endpoints, `authorship.html` and
seven frontend modules — was "retired as the spine" but still wired into `main.py`. It instantiated at import,
ran CPU-bound work synchronously inside `async` handlers (blocking every concurrent request), pulled spaCy /
HDBSCAN / ruptures / nltk / openai into the image, doubled the attack surface, and its README described an
architecture (`unstructured` dual-pass parsing) that never actually ran because the dependency was absent.
Its measured detection quality was near-noise (F1 ≈ 0.40, `research/HONEST_AUDIT.md`).
**Decision:** Delete it — backend services, prompts, endpoints, scripts, legacy frontend, and its dependencies.
Keep the research record (`research/`, `research/legacy_prism_diagnostic.md`) as history. Nothing is lost:
every file remains in git history at `b095257` and earlier (SHAs changed on 2026-09-06 when the PAN corpus was purged from history — see PROGRESS).
**Consequences:** `requirements.txt` drops to 12 direct dependencies; the image no longer needs a compiler; the
API surface is exactly `/api/v1/check`, `/api/v1/check/{id}`, `/health`, `/health/ready`. Anyone who wants the
old engine checks out the tag/commit. The PDF parser it owned is replaced by a checker-specific one (ADR-0019).

## ADR-0019 — Backend re-architecture: `app/` + `worker/` + pipeline-owned parsing; bounded, ephemeral, observable
**Status:** Accepted (2026-09-06)
**Context:** `main.py` (872 lines) mixed routing, an in-process job queue with an *unbounded* backlog, document
extraction and the legacy engine. Every queued check held up to ~520 MB of raw upload in RAM with no aggregate
cap and no TTL — a one-line memory DoS, and a contradiction of the "ephemeral-by-default" promise. Parsing
lived outside the pipeline (so the eval harness could never exercise the real PDF path) and used the legacy
parser's policy: every paragraph under 80 characters was silently dropped — for a plagiarism checker, a
passage never checked. There was no auth, no rate limit, no response schema, no request correlation, and
`/` said "ok" before the model existed.
**Decision:**
1. **Composition root** `app/factory.py::create_app(settings)`; `main.py` is a two-line shim. All operational
   knobs in `app/settings.py` (pydantic-settings, `PRISM_*`), nothing else reads the environment.
2. **Contract:** Pydantic response models for every endpoint (`app/schemas.py`); the API is versioned at
   `/api/v1`; results carry an `engine` block (version, model, both thresholds, rerank, coverage statement) so
   reports and UIs describe the method from data, not from copy that goes stale.
3. **Bounded worker** (`worker/`): `BoundedExecutor` refuses with **503 + Retry-After** when the pending queue
   is full; `InMemoryJobStore` and `TTLCache` purge by **time** as well as count; an aggregate per-request byte
   cap plus a `Content-Length` pre-check. Worst-case upload memory = `max_pending_jobs × max_request_bytes`,
   a number, not a hope. `JobStore` is a Protocol so W7's Postgres store is a new class, not surgery.
4. **Per-IP rate limiting** on submission (fixed window, in-process; the key becomes the user at W7).
5. **Parse is a pipeline stage** (`ParseStage`) backed by `services/document_parser.py`: keeps every block with
   real words, strips repeated running headers/footers and page numbers, **excludes and reports** the reference
   list, re-joins hyphenated line breaks, enforces page and character caps, handles encrypted/corrupt PDFs.
6. **Observability:** `X-Request-ID` in/out, `request_id`/`job_id` on every log line via contextvars, optional
   JSON logs, per-stage `timings_ms` in every result, `/health` (snapshot) and `/health/ready` (503 until the
   model is warm), optional Sentry.
7. **Quality gates in CI:** ruff blocking, coverage floor 80%, Docker build + readiness smoke, browser E2E,
   and the public-dataset benchmark gate (ADR-0020).
**Consequences:** 102 offline tests (was 57). The matcher, modelhub and eval packages are untouched in spirit —
this was a refactor of the edges, not the core. Breaking change for any client of the old `/api/check` path.
**Not done (deliberately):** authentication and persistence (W7), a distributed rate limiter (unnecessary on
one box), OCR for scanned PDFs.

## ADR-0020 — Honest regression gates on public data, at the confident cutoff; source-sentence budgeting by relevance
**Status:** Accepted (2026-09-06)
**Context:** ADR-0017 declared `python -m eval.run_pairs` "the quality gate", but it was not in CI, and its
provisional thresholds (`FPR ≤ 0.15` at 0.66) would have failed on every product-relevant dataset (measured
FPR at 0.66: STS-B 0.234, QQP 0.451, MRPC 0.643). A gate nobody runs, set at a level nothing passes, is
documentation, not a gate. Separately, the matcher truncated large reference sets to the *first* 6000 source
sentences in upload order — with 25 references the last ones were never compared, and only a warning said so.
**Decision:**
1. Gates live in `eval/gates.json` as data, **per dataset**, evaluated at the **confident cutoff (0.78)** — the
   score the product presents as a confirmed match — and set from the measured 2026-08-30 baseline with a
   small margin (recall −0.04, FPR +0.02). They are **regression tripwires, not targets**, and the file says so
   beside each baseline. PAWS is reported but not gated (its distributions coincide; it tests equivalence, not
   derivation — ADR-0017). CI runs the gate on STS-B, MRPC and QQP (validation splits; QQP sampled to 3000)
   on every push.
2. When source sentences exceed the embedding budget, keep the **top-N by TF-IDF similarity to the document
   across all sources** instead of the first N. Model-free and cheap; the warning states exactly what was
   searched and that paraphrases sharing almost no words may be missed.
**Consequences:** A model or threshold change that regresses a public set now fails the build with the number
that regressed. Tightening a gate is a deliberate act after a measured improvement. The synthetic 32-case set
remains a smoke tripwire only.

## ADR-0021 — Retrieval depth (W4b): Semantic Scholar as a keyed provider; open-access full text via OA links
**Status:** Accepted (2026-09-06)
**Context:** Academic sources were abstracts only (OpenAlex inverted index, arXiv summaries), so a copied
paragraph from a paper could at best appear as a *paraphrase-shaped* match against its abstract; verbatim
detection against the literature was impossible by construction. LAUNCH_PLAN §5.4 asked for Semantic Scholar
plus Unpaywall/arXiv/PMC full text. Probing: Semantic Scholar returns **429 without an API key**; OpenAlex
already exposes Unpaywall-derived OA locations (`best_oa_location.pdf_url`, `open_access.oa_url`); arXiv has a
PDF for every record.
**Decision:**
1. **Semantic Scholar is a third provider, enabled only when `PRISM_S2_API_KEY` is set.** Unauthenticated
   calls would fail predictably and pollute warnings; a key is free.
2. **Full text comes from the OA PDF links the providers already return** (arXiv `pdf_url`, OpenAlex
   `best_oa_location.pdf_url` / `oa_url`, S2 `openAccessPdf.url`). **Unpaywall is not called** — OpenAlex
   ingests it — and there is no separate PMC client: PMC PDFs arrive through those same OA locations.
3. `services/fulltext.py` treats every download as hostile input: http(s) only, loopback/private/link-local
   hosts refused (also after redirects), streamed with a hard byte cap (15 MiB), first bytes must be `%PDF`
   regardless of Content-Type, parsed by our own parser under its page/char caps, results *and* failures cached
   (1 h) so a popular paper is fetched once and a dead link is not hammered.
4. Budget: at most `academic_fulltext_max_docs` (8) downloads per check, chosen by **lexical overlap between
   the document and each candidate's abstract** (cheap, model-free), fetched concurrently, ≤2 link attempts each.
5. **Honesty in the data model:** `SourceDoc.kind ∈ {fulltext, abstract}` flows into `sources`, `per_source`,
   the UI ("abstract only" tag) and the report's coverage statement ("N with full text, M abstract-only").
   A user can always see whether a source was compared in full or only by its abstract.
**Consequences:** Verbatim matches against open-access literature are now possible. Each check may download up
to 8 public PDFs (nothing of the user's is sent — only the provider queries, as before); latency rises by the
download time, bounded by the 15 s per-fetch timeout and concurrency of 4. Full-text sources can be long, so
the matcher's relevance-based budgeting (ADR-0020) matters more, not less.

## ADR-0022 — Flag triage: deterministic remediation types, and the coach card as the primary view
**Status:** Accepted (2026-09-06)
**Context:** Detection alone tells an author *that* a passage matched, which is exactly the anxiety-producing,
non-actionable output the product exists to replace (LAUNCH_PLAN §13: "triage + honest coaching IS the product").
The pipeline had a `TriageStage` skeleton since W1. The question was what it may use as evidence.
**Decision:**
1. **Rules, not a model.** Triage is computed from four auditable signals — quotation marks immediately around the
   span, citation markers in the containing paragraph (numeric `[12]`, author-year `(Smith et al., 2020)`,
   narrative `Smith (2020)`, superscript), the ADR-0017 confidence band, and how many distinct sources contain the
   same verbatim text — producing one of eight types with a priority (1 = fix before submitting … 5 = attributed,
   nothing to do). Deterministic means reproducible, explainable to a user, and testable per rule; an LLM here
   would be unaccountable for a judgement that shapes what the author changes in their manuscript.
2. **Every type ships with plain-language `what` + `fix` text**, and a **CI-enforced test asserts none of that text
   suggests evasion** (no "lower the score", "beat the checker", "humanize"). The fix is always quote+cite, add a
   reference, or restate in your own words *keeping* the citation (ADR-0014).
3. **The coach card is the primary detail view** — what this is, the honest fix, and the signals it was derived
   from — shown *above* the side-by-side evidence, with a prioritised "What to fix" panel above the results and the
   same content in the downloadable report.
4. **Labels describe the text, never the person:** "Word-for-word, not cited", not "Copied/plagiarised". Every
   card lists the signals it used, so a wrong call is visibly wrong rather than mysterious.
5. **Limits are stated in the product, not just the code:** citation detection is pattern-based and only looks at
   the containing paragraph (a citation elsewhere in the paper is not seen), and self-reuse cannot be detected
   without the author's prior work. That sentence ships in the UI panel and the report.
**Consequences:** `TriageStage` is live after `LocalizeStage` (it needs paragraph context) and fails soft — an
internal error leaves matches un-triaged with a warning rather than failing the check. Each match gains `triage`;
the result gains `triage_summary` (counts, prioritised action items, method note); both are in the Pydantic
contract. Next: W9 replaces the *static* `fix` string with per-flag LLM prose, constrained to this same type and
the shown source, with a matcher post-filter — the rules stay the backbone, the LLM only phrases them.

## ADR-0023 — Cache sentence embeddings by (model, text); the re-check loop is 6× faster
**Status:** Accepted (2026-09-06)
**Context:** After open-access full text landed (ADR-0021) a real check took **50 s**, and the W4b measurement
showed the cost was *not* the PDF downloads. Benchmarked directly on this CPU: **6 000 source sentences take
77–93 s** to embed (batch 64 fastest; 128/256 worse). Embedding is the product's dominant cost, and the same
sentences are embedded over and over — most importantly in the **re-check after edits**, which is the core
product loop (W10: "before/after re-check") and where the manuscript changes but the sources are byte-identical.
**Decision:** A process-wide LRU of sentence embeddings keyed by **`(model_key, sha1(text))`**.
1. **Keyed by text, not by source.** The relevance budget (ADR-0020) selects a *different subset* of a source's
   sentences for each manuscript, so a per-source key would miss on every new document. Text keys also pick up
   repeated boilerplate and sources shared across manuscripts.
2. **Source sentences only.** The manuscript's own sentences change every check; caching them would fill the
   cache with single-use entries and evict the useful ones.
3. **`model_key` namespaces every entry**, so swapping the bi-encoder (W3/W5) can never reuse stale vectors.
4. **Bounded in entries, not bytes** (default 50 000 ≈ 75 MB at 384 dims), so the ceiling does not silently move
   when the model's dimensionality changes. `PRISM_EMBEDDING_CACHE_ENTRIES=0` disables it.
5. **The cache can never break a check:** any failure in the cache path logs and degrades to a plain embed, and a
   test asserts that. Vectors are stored read-only so a caller cannot corrupt a shared entry in place.
6. **Hit rate is exposed on `/health`** — an operator tuning the box needs to see it, not guess.
**Measured (this machine, 1 800 source sentences over 2 papers, manuscript edited between runs):**
first check **39.3 s** → re-check **6.6 s** = **6.0×**, 32.8 s saved; 1 800 hits / 0 misses on the second pass.
A cold first check is unchanged — this buys repeats, and says so.
**Consequences:** Memory grows to the configured ceiling on a busy box; that is the trade being made deliberately
and it is visible on `/health`. The remaining first-check cost is still real, so the W6 levers
(`PRISM_MAX_SOURCE_SENTENCES`, batch size on the actual VPS) stay open. **Found while building this:** the class
defines `__len__`, so an empty cache is falsy and `cache = cache or get_cache()` silently discarded an injected
cache — caught by the tests, fixed with `is None`.

## ADR-0024 — Measure the max-over-sources effect, and scale the confidence cutoff with corpus size
**Status:** Accepted (2026-09-06)
**Context:** Every number PRISM has ever published is **pairwise** — one candidate sentence against one source
sentence. The matcher does not work that way: for each document sentence it takes the **maximum similarity over
every source sentence**. With N sources that is N chances to score high, so the top score drifts upward with N.
ADR-0017 flagged this and called 0.78 a "lower bound", but the effect was never measured. `eval/corpus_scale.py`
+ `eval/run_corpus.py` measure it: build a distractor corpus of N sentences, ask how often a query sentence whose
paraphrase is **absent** still gets flagged (that flag rate *is* the FPR), and sweep N.
**Measured** (250 negative / 250 positive queries, bi-encoder; `eval/results/corpus_*.json`):

| corpus | mean top score, no true match (QQP) | p95 | FPR @0.78 |
|---|---|---|---|
| 100 | 0.343 | 0.505 | 0.000 |
| 1 000 | 0.508 | 0.763 | 0.048 |
| 3 000 | 0.575 | 0.882 | 0.108 |
| ~5 000 | 0.606 | 0.903 | — |

The drift is ≈**0.16 per decade of corpus size**, reproduced independently on QQP and STS-B. At 3 000 sentences
the 95th percentile of "best match for unrelated text" is **0.88 — above the 0.78 confident cutoff**. The
threshold that holds FPR ≤5% moves from 0.66 (N=100) to 0.90 (N=3 000) on QQP. A single fixed cutoff therefore
means something materially different for a 3-reference check than for a 6 000-sentence academic corpus — and W4b
full text puts real checks squarely in the latter range.
**Decision:** The confidence cutoff scales with the number of source sentences actually compared:
`confident(N) = clamp(base + k·log10(N / pivot), base, ceiling)` with `k=0.06`, `pivot=500`, `ceiling=0.92`
(`PRISM_CONFIDENCE_*`, `PRISM_CONFIDENCE_SCALING=false` restores a fixed cutoff).
* **`k = 0.06` is deliberately well below the measured drift.** This counteracts part of the effect rather than
  modelling it; the measurement is of the paraphrase pillar in isolation (no verbatim, rerank or relevance
  budgeting) on two datasets. A calibrated hedge, not a law.
* **The risk direction is safe.** Raising the cutoff can only move a match `confident → review`. The reporting
  floor is unchanged and every match is still shown, so the failure mode is "we asked you to check something we
  were unsure of" — never a false clean (ADR-0017's standing guardrail).
* **It is visible, not silent.** The result carries `confident_threshold` (applied), `confident_threshold_base`
  and `corpus_sentences`; a warning states the raise; the report footer explains *why* in plain language.
* The rerank stage re-decides the band against the **same** applied cutoff, so the two can never disagree.
**Consequences:** Large-corpus checks now yield more `review` and fewer `confident` labels — intended. The
measurement also makes the retrieval-quality argument concrete: the honest way to recover that recall is a better
reranker (W5) or tighter retrieval, not a lower bar. **Caveat carried forward:** the probe's distractors are
*unrelated* sentences, whereas production sources were *retrieved by similarity* and are topically close — so the
real-world effect is likely **larger**, not smaller. Re-measure against the full matcher once rerank is default-on.

## ADR-0025 — Relevance, not size, is what inflates a match score; and ADR-0024's probe was contaminated
**Status:** Accepted (2026-09-06)
**Context:** ADR-0024 shipped a confidence cutoff that scales with the number of source sentences, and carried
one caveat forward on purpose: its distractors were *unrelated* sentences, while production sources are
**retrieved by similarity** and therefore topically close, so "the real effect is likely larger". This ADR
re-measures with that fixed — and, in doing so, found a second problem nobody had flagged: the probe's central
guarantee, *no true match is in the corpus*, was only ever enforced **pairwise**. A query's labelled partner was
excluded; an unlabelled duplicate of it sitting in some other pair was not.

**Method** (`eval/corpus_scale.py`, four new knobs on `eval/run_corpus.py`):
* `--distractors retrieved` — order the pool by **descending similarity to the manuscript** and take the top N,
  which is how the product assembles a corpus: a 3-reference check is the head of the relevance ranking, a
  6 000-sentence academic corpus is that same head plus a long tail.
* `--pool <datasets>` / `--pool-only` — draw distractors from *other* datasets, so a true paraphrase of a query
  cannot be in the corpus at all.
* `--drop-above X` — remove every corpus sentence within X of any query and **report how many**, bounding what
  contamination is worth on a same-dataset pool.
* `--examples N` — dump the highest-scoring flags. Every one is a false positive *by construction*, so a human
  reading them can see whether the construction is lying.

**Measured** (bi-encoder, 250 negative / 250 positive queries, `eval/results/corpus_*.json`):

*Mean top score for a query with **no** true match — QQP:*

| N | same-dataset (ADR-0024) | same-dataset, dedup ≥0.90 | **retrieved**, dedup ≥0.90 | cross-dataset | cross-dataset **retrieved** |
|---|---|---|---|---|---|
| 100 | 0.343 | 0.343 | 0.372 | 0.223 | 0.335 |
| 500 | 0.463 | 0.459 | 0.518 | 0.308 | 0.414 |
| 1 000 | 0.508 | 0.504 | 0.567 | 0.349 | 0.430 |
| 3 000 | 0.575 | 0.569 | 0.595 | 0.399 | 0.435 |
| ~5–6 000 | 0.606 | 0.596 | 0.596 | 0.432 | 0.435 |

*FPR at the 0.78 cutoff, dedup ≥0.90:*

| N | QQP random | QQP **retrieved** | STS-B random | STS-B **retrieved** |
|---|---|---|---|---|
| 100 | 0.000 | **0.100** | 0.012 | **0.080** |
| 500 | 0.024 | 0.116 | 0.048 | 0.080 |
| 1 000 | 0.040 | 0.116 | 0.068 | 0.080 |
| 3 000 | 0.088 | 0.116 | — | — |

**Three findings, in order of how much they change what we believe.**

1. **Relevance dominates size, and it is worth 10–30× the corpus.** Order the corpus by relevance and the FPR is
   essentially *flat in N*: 87% of QQP's eventual false-positive rate is already present at **N=100**, and on
   STS-B it is 100%. A retrieved corpus of 100 sentences behaves like a random corpus of 1 000–3 000. This is a
   within-construction comparison — both arms carry the same contamination — so it is the most robust result here.
   **ADR-0024 therefore scales the cutoff against the smaller half of the effect.**
2. **ADR-0024's headline numbers were overstated.** On a corpus that *cannot* contain a true match (cross-dataset
   pool), QQP's FPR is **0.000 at every threshold and every size** — the top score never exceeds 0.634. On the
   same-dataset pool, dropping the 58 sentences within 0.90 of a query moves FPR@0.78 at N=3 000 from 0.108 to
   **0.088** and the p95 from 0.882 to **0.837**. The `--examples` dump shows why: the top "false positives" were
   real paraphrases QQP simply never labelled ("What is the funniest joke you ever heard?" / "What is funniest
   joke you've ever heard?", 0.99), and STS-B and MRPC turn out to **share source sentences** (0.998 on a
   "Lord Falconer …" pair). The 0.90 cut is itself conservative — the dump still shows genuine duplicates at
   0.876–0.890 — so **0.088 remains an upper bound**, and the true value is somewhere in 0.000–0.088 that no
   public pair-labelled dataset can pin down.
3. **The residual false positives are boilerplate, not topic drift.** What survives de-duplication is
   template text with different facts in it: *"The broad Standard & Poor's 500 Index was up 8.79 points, or 0.96
   percent, at 929.06"* vs *"The broader Standard & Poor's 500 Index gave up 11.91 points, or 1.19 percent, at
   986.60"* — **0.877**, opposite direction, different numbers. That is the ESL/boilerplate trap PAWS exists to
   test, arriving through the corpus door.

**Decision — change the evidence, not the behaviour.**
* **`k=0.06`, `pivot=500`, `ceiling=0.92` stay exactly as they are.** Finding 1 argues for a *lower* pivot and
  finding 2 for a *higher* one, and the honest width of the interval (FPR@0.78 for a small retrieved corpus is
  somewhere between 0.000 and 0.100) is wider than any refit would move the knob. Refitting on that would be
  fitting to noise, and the project's rule is that a number is only real if it was measured.
* **Every claim ADR-0024 makes is restated at its bounded value** here, in `CHANGELOG.md`, and in the
  `confident_threshold_for` docstring the product actually ships. The surviving justification for scaling is the
  *drift* — ≈0.17 per decade on a contamination-free corpus, which reproduces ADR-0024's 0.16 — not the FPR table.
* **The probe's honesty knobs are permanent, not one-off:** `--examples` is how this was caught, and
  `eval/data/README.md` now documents the contamination so the next person does not re-derive it.

**Consequences:** No user-visible change; the shipped cutoff is unchanged. What changed is what we may claim.
The decisive measurement is no longer available from public pair data — it needs the **full pipeline against
really-retrieved sources**, which is a W6 task on the deployed box (take an OA paper, let the live retriever
assemble its corpus, and score passages known not to derive from it). Finding 3 is a product lead, not just an
eval one: numeric/boilerplate templates are worth a matcher-side signal, because no threshold separates them.

## ADR-0026 — Same shape, different figures: a numeric guard, and the sentence splitter that hid the problem
**Status:** Accepted (2026-09-06)
**Context:** ADR-0025 finding 3 said the false positives that survive de-duplication are not topical drift but
**template text with different facts in it** — two S&P-500 report sentences, opposite directions, different
numbers, cosine **0.877**. No cosine threshold separates those, because the sentences really are near-identical
in form. That calls for a second, orthogonal signal. Building one exposed something worse first.

### The bug the guard walked into
The matcher's sentence splitter was `[^.!?\n]+(?:[.!?]+|\n+|$)` — **every period ends a sentence**. So

    "The broad Standard & Poor's 500 Index was up 8.79 points, or 0.96 percent, at 929.06."

was split into `"The broad Standard & Poor's 500 Index was up 8."` plus three fragments, and the fragments fell
under `min_sentence_words` and were **dropped entirely**. The passage was not merely embedded as a truncated
stub — most of it was never compared against anything. This is a checker whose users write `p = 0.05`,
`Fig. 3`, `et al. 2019` and `J. R. R.`; the flaw sat in the middle of its core loop.

**Measured on the eval corpora:** the old rule over-split **19.9%** of MRPC sentences (news prose, full of
figures), 5.8% of STS-B and 4.2% of QQP. Academic prose with statistics in it is worse, not better.

**Decision — rules with named exceptions, not a library.** `split_sentences()` treats a period as a boundary
unless it is between digits (`8.79`), the dot of a listed abbreviation (`et al.`, `Fig.`, `approx.`), an initial
(`J. R. R.`), or followed by a lower-case letter (`www.example.com`). Newlines always break, because in a PDF the
line structure is the only sentence signal a heading or list item has. Offsets are preserved and the spans tile
the text exactly, so character-level localisation is unaffected. **No spaCy/nltk/pysbd**: ADR-0018 deleted the
last heavy NLP dependency, and a model download for sentence boundaries is not a trade this project makes — the
exceptions above are auditable, testable one by one, and cost nothing.

### The guard
`services/numeric_guard.py` compares the **multiset of numbers** in the passage and its source (digits plus small
number words, so "five" matches "5") and reports their Jaccard overlap. A confident paraphrase match whose
overlap is at or below a gate is moved to **`review`**.

**Measured** at the 0.78 cutoff, per dataset, over pairs where both sides state a number
(`eval/results/numeric_*.json`, `python -m eval.run_numeric mrpc stsb qqp paws`):

| dataset | coverage | negatives caught | positives softened | ratio |
|---|---|---|---|---|
| STS-B | 14.5% | **72.4%** | 2.0% | 36.9× |
| QQP | 9.5% | 30.2% | 9.6% | 3.15× |
| MRPC | 42.6% | 24.0% | 8.2% | 2.91× |
| PAWS | 47.2% | 0.2% | 0.0% | silent |

**The gate is 0.20 because that is where the ratio peaks** — independently on MRPC (2.91×) and QQP (3.15×), and on
STS-B's plateau. Above it the ratio falls on two of the three; below it, pairs whose only shared number belongs to
a **name** ("the S&P 500 Index", "a Boeing 747") read as agreeing when no fact is shared at all. PAWS is untouched
by design: its negatives are word-order swaps that keep every number, and a signal that pretends to solve PAWS
would be lying.

**Constraints, all enforced by tests:** paraphrase only — never verbatim (identical text has identical numbers)
and never translated (numerals and decimal separators legitimately differ); it moves exactly one band,
`confident → review`, and never touches the reporting floor; the match, its score and its source stay fully
visible; `PRISM_NUMERIC_GUARD=false` disables it and `PRISM_NUMERIC_GUARD_GATE` retunes it.

### Does this hand someone an evasion technique?
It has to be asked, because ADR-0014's boundary is absolute. Changing the figures in a copied sentence would move
it from `confident` to `review` — but the match is still **reported, with its source, at its real similarity**;
`review` means "read this yourself", not "cleared". The verbatim pillar is untouched, so copied wording still
lands as `confident` on its own. And the thing being described — altering the numbers in one's own manuscript — is
data fabrication, a graver problem than the one it would evade. The triage text says none of this to the user: it
explains why the band is what it is and asks them to compare the two passages. The existing CI test that forbids
evasion wording in guidance covers the new note.

**Consequences:** More `review`, less `confident`, on exactly the class of match that measurement says is least
trustworthy — the intended direction, and the same safe direction as ADR-0024. The splitter fix is the larger
change of the two: every check now compares whole sentences, so scores on numeric prose move (up or down) and the
ADR-0024/0025 corpus calibration was measured with the *old* splitter — a point for the W6 re-measurement to
carry. Coverage is honest and stated: the guard is silent on the 53–90% of pairs where one side states no number.

## ADR-0027 — Audit the lockfile in CI, and the 16 advisories that were already there
**Status:** Accepted (2026-09-06)
**Context:** The backlog carried "`pip-audit` step in CI once the lockfile has settled" as a small chore. It had
settled. Running it once, before writing any CI, turned the chore into a finding.

**Decision — audit the lockfile, not a fresh resolve.** `requirements.lock` is the exact set the production image
installs, so it is the set that can actually be exploited; a resolve done at CI time audits a *different*
dependency graph than the one shipped. `pip-audit --strict --no-deps --disable-pip -r requirements.lock` reads the
pinned versions directly: no resolver, no downloads, seconds rather than minutes. Two mechanical details, both
learned the hard way:
* `torch==2.14.0+cpu` is a local version identifier that exists only on the PyTorch index, so the audit step
  normalises `+cpu` away — the advisories for the CPU build are the advisories for the version it is built from.
* The lockfile header is now **plain ASCII**. It contained an em dash, and `pip-audit` reads requirements files
  with the platform's default codepage — on Windows that is cp1252, which cannot decode it, and the audit died
  with a `UnicodeDecodeError` rather than a security answer. A file that tooling must read is not the place for
  typography.

**What the first run found — 16 advisories across 4 packages, every one with a fix available:**

| package | pinned | advisories | fixed in |
|---|---|---|---|
| `python-multipart` | 0.0.9 | **7** | 0.0.31 |
| `starlette` | 0.38.6 | **7** | 1.3.1 |
| `requests` | 2.32.5 | 1 | 2.33.0 |
| `python-dotenv` | 1.0.1 | 1 | 1.2.2 |

The first two are not incidental: `python-multipart` parses **every file a user uploads to PRISM**, and
`starlette` is the ASGI core under FastAPI. This is the whole argument for the step existing — nobody had looked,
and looking took one command.

**The upgrade that clears them:** `fastapi 0.115.0 → 0.141.1` (it requires only `starlette>=0.46.0`, so starlette
moves 0.38.6 → **1.6.0**), `python-multipart 0.0.9 → 0.0.32`, `python-dotenv 1.0.1 → 1.2.3`,
`requests 2.32.5 → 2.34.2`. That last one forced one more: `arxiv 2.1.3` pins `requests~=2.32.0`, so `arxiv` moves
to **4.0.1** — two majors, but its API is unchanged at all three of our call sites
(`Client(page_size, delay_seconds, num_retries)`, `Search(query, max_results, sort_by)`,
`SortCriterion.Relevance`), which was checked by signature before the pin moved.

**Verified, not assumed:** ruff clean · 215 tests green on the new stack · the app starts under a real uvicorn and
`/health` answers · browser E2E 2/2 with 0 console errors (FastAPI's `TestClient` would not have caught an ASGI
regression across a starlette major) · `pip-audit` reports **no known vulnerabilities**.

**The step is blocking.** An advisory with no fix available is added inline as
`--ignore-vuln <ID>   # <date> <who looked> — why it cannot reach us`, so an exemption is a decision on the
record with a name against it. Deleting the step to go green is not a maintenance option.

**Consequences:** Dependency drift now surfaces on every push instead of at the first incident report, and the
same command is in `requirements-dev.txt` so it can be run locally before pushing. The cost is that an upstream
advisory can turn CI red on unrelated work — which is the point, and the ignore convention is the release valve.

## ADR-0028 — Hard-wrapped plain text was checked as line fragments, not sentences
**Status:** Accepted (2026-09-06)
**Context:** ADR-0026 fixed sentence segmentation on the *punctuation* side. That raised the obvious follow-up
question — is the rest of the input path sound? — so the parser was run against a real academic PDF
(*Attention Is All You Need*, 15 pages) rather than the synthetic fixture. The PDF path came out clean: 4 969
words, 81 reference entries correctly excluded, no ligature or hyphenation artefacts, 247 sentences at a median
of 17 words. The **text** path did not.

`_plaintext_blocks` splits on blank lines and never ran `_clean_block`, so single newlines survived into the
matcher — where a newline ends a sentence. A manuscript wrapped at 60–80 columns, which is what `.txt` exports,
LaTeX sources and hand-authored Markdown look like, therefore reached the encoder as **line fragments**, and any
fragment under `min_sentence_words` was dropped without trace. The PDF path was unaffected because `_clean_block`
already collapses line breaks — so the same manuscript behaved differently depending on the format it arrived in.

**Measured** — one wrapped paragraph checked against a genuine paraphrase of itself:

| | units embedded | paraphrase matches | best similarity |
|---|---|---|---|
| before | 5 fragments | **0** | 0.000 |
| after | 2 sentences | 2 | **0.875** |

A real paraphrase, missed completely. Not a degradation — a miss.

**Decision — undo *wrapping*, keep deliberate line structure.** `_unwrap()` joins a line break only when the
previous line does not finish a sentence (`.!?:;`) **and** the next line begins lower-case or with a digit. That
is what a hard wrap looks like. Headings, list items and anything beginning with a capital keep their break, so a
bulleted list is still a list rather than one long pseudo-sentence. Hyphenation across a wrapped line is rejoined,
matching what the PDF path already did.

The alternative — collapsing every newline, exactly as `_clean_block` does — would make the two paths identical in
one line of code, and was rejected: in plain text a line break can be real structure, and PDF line breaks are
layout noise from a column extractor. The paths differ because their inputs differ, and the property that matters
is that the *same prose* reads the same either way, which is now a test.

**Consequences:** `.txt` and `.md` manuscripts are checked as prose for the first time. Documents that were
quietly under-checked will now report more matches — an increase that is a fix, not a regression, and worth saying
out loud if anyone compares an old result to a new one. Tests 215 → 221. **The pattern is now twice-confirmed:
both bugs were silent, both were in the path between the user's text and the encoder, and both were invisible to
a green suite because every fixture was clean, unwrapped prose.** Fixtures that look like real manuscripts are
worth more than more assertions about tidy ones.

## ADR-0029 — Durable job state: `PostgresJobStore` behind the existing seam, verified by a shared contract
**Status:** Accepted (2026-09-06)
**Context:** ADR-0019 left a five-method `JobStore` Protocol as the W7 seam and an in-process implementation
behind it, with the consequence spelled out in `CLAUDE.md`: *one uvicorn worker, one replica*, and every
in-flight result lost on restart. W7 proper is accounts + metering + privacy; this is its storage half, done first
because it is the only part that needs no external account to build and can be verified end-to-end today.

**Decision — the same Protocol, a second implementation, one contract suite for both.**
* `worker/postgres_store.py` implements `create / get / update / sweep / __len__` over psycopg 3 with a small
  pool. `created`/`updated` are **epoch floats in `DOUBLE PRECISION`**, exactly as `JobRecord` holds them, so the
  TTL arithmetic is the *same expression* as the in-memory store's — no timezone, no app-vs-database clock
  drift, and `sweep(now=…)` stays injectable for tests.
* **`update()` whitelists its columns.** The runner only ever sets `status`, `result`, `error`; a `**fields` API
  that interpolates keys into SQL is how a bug becomes an injection, so unknown keys raise. A test passes
  `owner="x; DROP TABLE …"` to make sure.
* **Schema is one idempotent `CREATE TABLE IF NOT EXISTS`** at start. No migration framework: the project's rule is
  no dependency without a measured need, and a single statement is auditable in a way a migrations folder is not.
* **Ephemeral-by-default still holds.** Rows expire on the same `ttl_seconds`, are swept on every `create` and on
  read, and `max_jobs` still bounds by count, oldest first. Durability buys restarts and replicas — not retention.
* **Selected by configuration:** `PRISM_DATABASE_URL` set → Postgres; unset → memory. The pool is closed in the app
  lifespan. `/health` reports `store: memory | postgres`.
* **The contract is one file, parametrised over both stores** (`tests/test_job_store_contract.py`): snapshots not
  shared state, TTL expiry on read, injected-clock sweep, count bound, unicode/nested result round-trip, silent
  no-op on unknown ids. The in-memory store runs it always; the Postgres store runs it when
  `PRISM_TEST_DATABASE_URL` is set — **CI provides a `postgres:16` service container and fails the job if the
  Postgres half was skipped**, so a green CI run is a real Postgres run, not a skipped one.

**Found on the way — a latent circular import.** `worker.runner` imported `app.logging_config` and
`app.settings`; `app/__init__` eagerly imported `factory`; `factory` imports `worker`. Any test module that
imported `worker` before `app` failed with *"cannot import name 'CheckRunner' from partially initialized module"*
— which `tests/test_worker.py` does, and it only passed in the suite because `test_check_api.py` sorts first and
imports `app`. Fixed structurally: the two `ContextVar`s moved to the dependency-free `utils/context.py`
(`app.logging_config` re-exports them), and `app/__init__` resolves `create_app` lazily via module `__getattr__`
while still exporting settings eagerly (`app.settings` has no app-internal imports). `import worker` now works
cold, and `tests/test_worker.py` passes alone.

**What this does and does not change.** Job *state* is now shared and durable: a client can poll
`GET /api/v1/check/{id}` on a different replica from the one that accepted the upload, and a restart no longer
loses every result. *Execution* is still the in-process `BoundedExecutor` on the replica that accepted the job;
the result cache and the per-IP rate limiter remain in-process. Multiple replicas are therefore **safe for
reads** and still **one-writer-per-job** — a distributed queue is not this ADR.

**Verified:** ruff clean · **231 passed, 11 skipped** locally (the 11 are the Postgres half, skipped *visibly*) ·
`import worker` and `tests/test_worker.py` clean in isolation · lockfile regenerated with `psycopg[binary] 3.3.5`
+ `psycopg-pool 3.3.1`, ASCII header kept, `pip-audit` clean · the Postgres half is verified by the CI run for this
commit, and CI is built so it cannot pass with that half skipped.

**Consequences:** `CLAUDE.md`'s "one replica" gotcha is now conditional on `PRISM_DATABASE_URL`. The W6 runbook
gains an optional Postgres (Hetzner's managed one, or a container on the same box). The rest of W7 — Supabase JWT
as a FastAPI dependency, per-user ownership on `GET /check/{id}`, quota → 402 — builds on this table and stays
open. Two more ASCII lessons for the record: a pytest skip reason with an em dash makes pytest's final summary
line vanish on a cp1252 console, and `-q` on top of `addopts = -q` suppresses it entirely.

## ADR-0030 — Accounts without a gate: JWT verification, ownership, and a per-user quota
**Status:** Accepted (2026-09-07)
**Context:** ADR-0029 made job state durable. This is the rest of W7 that can be built without an account to hand:
verifying the token Supabase Auth issues, tying a job to the user who submitted it, and replacing the per-IP
limiter with a per-user quota for signed-in users. It is built and tested against **self-signed tokens**; pointing
it at a real project is one environment variable (`PRISM_AUTH_JWT_SECRET` or `PRISM_AUTH_JWKS_URL`).

**Decision — anonymous stays the default; three rules that do not bend.**
* **Nothing changes until it is configured.** No secret and no JWKS URL means the product runs exactly as before
  W7: the self-check use case (ADR-0014) does not require an account, and the E2E suite proves the anonymous path
  still works end to end. `/health` says `auth: off | optional | required` so an operator can see the mode.
* **Rule 1 — a presented token is always verified.** Even with `auth_required=false`, a bad, expired or
  wrong-audience token is a **401**, never a silent downgrade to anonymous. A client that believes it is signed in
  must never quietly get anonymous limits. A token sent to a server with no verifier configured is also a 401.
* **Rule 2 — `auth_required` gates the endpoints, not the verification.** On: no token is a 401 on both submit and
  poll. Off: no token is an anonymous principal.
* **Rule 3 — ownership answers 404, not 403.** A job another user owns is indistinguishable from one that never
  existed. Anonymous jobs keep `owner = NULL` and stay readable by id, as before (ids are 128-bit random).
* **Two token generations, one verifier.** HS256 with the project JWT secret (classic Supabase) and RS256/ES256
  via a JWKS document (asymmetric projects). JWKS keys are cached for an hour; an unknown `kid` triggers exactly one
  refresh, then fails. The algorithm in the token header must match the key it names — no confusion attacks. Only
  `sub`, `email` and `role` are read; nothing else in the token is trusted or stored. A 30-second leeway absorbs
  clock skew (the tests originally used tokens expired by 5 s and were surprised — that is the leeway working).
* **Quota is a ledger, not a job count.** Jobs expire on a 30-minute TTL, so a daily limit cannot be derived from
  the jobs table. `worker/usage.py` is an append-only ledger with the same two backends and the same contract
  discipline as the job store (memory always; Postgres in CI, sharing the job store's pool). It records
  **acceptance**, not completion — a check that fails after queueing still consumed capacity, and a rejected
  upload (400/413) records nothing. Over the limit is **402 Payment Required** with `X-Quota-Limit` /
  `X-Quota-Used` headers and a plain sentence, per the launch plan's "402 + upgrade CTA". `PRISM_QUOTA_CHECKS=0`
  (the default) is unlimited. Signed-in users are governed by the quota **instead of** the per-IP limiter;
  anonymous users keep the limiter.
* **Ephemeral-by-default is unchanged and now nameable.** The manuscript text and every excerpt live only in the
  job record, which the TTL purges from either store; the ledger holds an owner id and a timestamp, nothing else.
  There is no new retention anywhere in this ADR.

**The frontend does the minimum.** `authHeaders()` attaches `Authorization: Bearer` when a session token exists
(`window.PRISM_TOKEN` or `localStorage.prism_token`); 401 and 402 fall through to the server's own sentence. The
sign-in UI itself (supabase-js, magic link) is deferred until a real project exists — there is nothing to sign
into yet, and a fake flow would be theatre.

**Verified:** 255 passed, 18 skipped locally (the Postgres halves of both contracts, visibly) · the JWKS path is
tested with generated RSA keys and a stubbed fetch, including cache hits and the single refresh · ownership,
quota-per-user, quota-not-consumed-by-rejections and limiter-bypass-for-accounts each have a test · browser E2E
2/2 on the anonymous path with `/health` reporting `auth: off` · `PyJWT[crypto] 2.13.0` added, lock regenerated,
ASCII header kept, `pip-audit` clean · the Postgres halves run in this commit's CI, which fails if they skip.

**Consequences:** W7 is now code-complete on the backend; what remains needs the owner: a Supabase project (one
secret or one URL), the sign-in UI against it, and the decision of what the free quota is. The per-IP limiter's
docstring promise — "when accounts land the key becomes the user id" — is kept in spirit by the quota rather than
by rekeying the limiter, because a fixed window per IP and a daily budget per account are different tools.

## ADR-0031 — Honest coaching: a model phrases it, the rules decide it, the matcher polices it
**Status:** Accepted (2026-09-07)
**Context:** LAUNCH_PLAN §13 calls the per-flag honest-remediation experience *the product and the moat*. W8
shipped its deterministic half — eight rule-typed flags with static what/fix text (ADR-0022). W9 is the phrasing:
short, specific, per-flag guidance an anxious author can act on alone. It has to be built so that the one thing
ADR-0014 forbids — helping someone *hide* reuse rather than fix it — is impossible by construction, not merely
discouraged by a prompt.

**Decision — `services/coach.py` + a real `CoachStage`, off until a key is configured.**
* **The rules still decide what a flag is.** The model receives the triage type, the signals, the flagged
  passage and the matched source excerpt — and nothing else. It returns four short strings:
  `what_it_is`, `why_flagged`, `honest_fix`, `do_not`. It cannot change the type, the priority or the band.
* **The matcher is the post-filter.** Every field the model returns is scanned for any run of **eight or more
  words** copied from the source excerpt *or* from the author's own passage. A hit replaces that field with the
  rule's static text and marks it `filtered`. Coaching can therefore never hand the author copied text, and never
  "helpfully" rewrite their sentence — the plan's *no auto-rewrite anywhere*, enforced in code.
* **An evasion lexicon, deliberately narrow.** Language whose purpose is beating a detector — "lower the score",
  "beat the checker", "avoid detection", "humanize", "paraphrasing tool", "synonyms to pass" — is replaced the same
  way. The first draft also banned "change a few words", and the suite immediately caught it flagging the
  project's own rule text: *"Do not just change a few words — that is still copying."* Honest guidance has to be
  able to name the bad practice in order to forbid it; only instrumental evasion is banned.
* **Bounded, cached, priced in the open.** At most `coach_max_per_check` calls per check (default 3, highest
  priority first, ties to higher similarity; priority-4/5 flags never get a call), a process-wide daily cap, a
  per-call timeout, and a cache keyed by (model, rule, passage, source) so the same flag never costs twice.
  Reported token usage becomes `estimated_cost_usd` in the result from the model's list price — an estimate an
  operator can check against the bill, never a claim of the exact charge, and `0.0` for a model with no price on
  file rather than a guess.
* **Sends the minimum.** Only the two excerpts and the rule label leave the server. A test asserts the prompt
  contains the passage and the source and is under 2 500 characters — never the manuscript (ZDR-friendly,
  LAUNCH_PLAN §11).
* **Fails soft, says why.** No key, a timeout, a 5xx, malformed JSON — the author sees the rule text, the check
  succeeds, and `coach_summary.skipped_reason` / `errors` say what happened. A partial JSON object is accepted
  and its missing fields are the rule text, marked `filtered`.
* **Always labelled.** Every card carries `ai_written: true` and `source_visible: true`; the UI prints
  *"AI-written guidance, grounded in the source shown below"* and, when the post-filter acted, how many parts it
  replaced. The report's per-match fix line says the same.
* **Provider is a settings knob** (`coach_provider`, currently `openai`, model `gpt-4o-mini` per LAUNCH_PLAN §4).
  The client is a four-line Protocol over `requests` — no SDK — so a second provider is an adapter, not a rewrite.

**Found and fixed on the way — a red CI run of my own making.** The ADR-0030 push failed in CI on exactly one
test, `test_postgres_ledger_can_share_the_job_store_pool`: its teardown dropped the store's table and *then*
called `len(store)` on it. The other 272 tests, every Postgres half included, passed. It could not be reproduced
locally because nothing here had a Postgres — so now something does: `scripts/pg_tests.py` starts a
self-contained server from the `pgserver` wheel (a dev dependency; no Docker, no system install), runs pytest
with the DSN set, and tears it down. **293 passed, 0 skipped** against it. A "verified in CI" claim is only
honest if a developer can reproduce it at their desk.

**Verified:** ruff clean · 20 coaching tests (selection, budget, cache, soft failure, the copy post-filter both
directions, the evasion filter, static-text audit, prompt minimality, cost arithmetic, stage integration) ·
275 passed / 18 skipped without a database, **293 / 0 with one** · browser E2E 2/2 with coaching unconfigured
(the rule-text path the product ships with today) · Postgres halves run in this commit's CI, which fails if they
skip.

**Consequences:** W9 is code-complete on the backend and dark by default: `PRISM_COACH_ENABLED=true` plus
`PRISM_OPENAI_API_KEY` turns it on. What it needs from the owner is the key, a Zero-Data-Retention agreement on
that account (LAUNCH_PLAN §11), and a first read of real output — the prompt has been tested for what it may not
do, not yet for how well it explains. The per-*account* dollar ceiling is W11's, with payments; the per-process
daily cap stands in until then.

## ADR-0032 — The submission-risk report and the before/after re-check
**Status:** Accepted (2026-09-07)
**Context:** W10 in the launch plan: extend the report with a risk band, a fix checklist and AI-use disclosure
guidance, carry the "reduces risk, not a guaranteed pass" footer, and close the product's core loop — check,
fix, **re-check** — using the result cache so the second run is cheap. This is the last piece of the pipeline's
promised shape (`… → triage → coach → report`) and it is deliberately the simplest: two pure functions.

**Decision — `services/report.py`: deterministic, assembled by the runner, never a pass/fail.**
* **A band with its reason.** `act` — at least one flag needs fixing outright (a priority-1/2 triage item);
  `look` — only cited paraphrases or inconclusive matches, read them side by side; `clear` — nothing matched
  *the sources that were checked*. The `clear` reason says exactly that, because coverage is the only thing the
  claim rests on (LAUNCH_PLAN §11). No band is called "pass", and the footer on every export says why.
* **A checklist, not a verdict.** The triage's action items, priority-ordered, plus two standing items every
  author should do regardless: confirm the reference list, and add an AI-use disclosure if the journal asks.
* **AI-use disclosure guidance, and an honest line about AI-text detection.** The detector is deferred
  (ADR-0016), so the report says *"not performed"* rather than printing a number nobody measured. The
  disclosure text says plainly that this checker makes no claim about AI-written text.
* **The re-check is a diff keyed by what was matched against.** `compare(previous, current)` keys each match by
  (type, source id, normalised source excerpt) — not by position — so a flag counts as *resolved* only when the
  source passage it matched no longer has a counterpart; moving a paragraph resolves nothing. Output: resolved /
  new / remaining counts, before/after snapshots (similarity, confident %, items to fix, review count), deltas,
  and up to five short examples each way. `same_filename` is reported rather than assumed.
* **`compare_to` follows the ownership rule.** `POST /api/v1/check` takes an optional earlier job id; an unknown,
  expired, unfinished or *someone else's* job is a 404, exactly as `GET` (ADR-0030). A test proves the foreign
  and anonymous cases.
* **Computed outside the result cache on purpose.** The report is part of the cached result (deterministic from
  it). The re-check is not: the same manuscript compared against a *different* earlier job is a different
  answer, so the runner attaches it after the cache lookup and the cached result stays pure.
* **The skeleton `ReportStage` is gone.** The report needs the coverage statement and the previous job, which
  only the runner has; a stage that could not compute what it was named for was architecture theatre.

**Frontend:** the results view gains a report panel (band, checklist, before/after chips), the downloadable
report gains the same plus the disclosure text and the scope footer, and checking the **same file again** sends
`compare_to` automatically — that is the loop the product exists for.

**Found on the way:** the `engine.coach_model` / `coach_estimated_cost_usd` fields ADR-0031 added were missing
from the `EngineInfo` schema, so Pydantic dropped them from every response silently. Added, with a test that
reads them back through the API.

**Verified:** ruff clean · 11 report tests (bands, checklist order, footer/disclosure invariants, diff
semantics, whitespace-insensitive keys, and a live API re-check where the edited fixture resolves a flag and
lowers similarity) · a `compare_to` ownership test · 287 passed / 18 skipped without a database,
**305 / 0** against the embedded Postgres · browser E2E 2/2 with 0 console errors.

**Consequences:** The pipeline's promised shape is complete and every stage is real. What the report *cannot*
say — how a specific journal's checker will score the same manuscript — it says it cannot. W11 (payments +
legal) and W12 (polish + launch) remain, and both need the owner before code.

## ADR-0033 — Fixtures that look like real manuscripts; and the two bugs they found on day one
**Status:** Accepted (2026-09-14)
**Context:** ADR-0026 (the splitter truncated any sentence containing a decimal and dropped the remainder) and
ADR-0028 (hard-wrapped `.txt`/`.md` was compared line by line) were both silent, both sat between the user's text
and the encoder, and **both survived a fully green suite**. They survived for one reason: every fixture in that
suite was clean, unwrapped, one-sentence-per-line prose with no decimals, no abbreviations, no tables and no
citations. Nothing in it resembled a document a person would upload. A suite that cannot fail on realistic input
is not evidence about realistic input.
**Decision:**
1. **One canonical realistic manuscript** (`tests/fixtures/`) carrying what real papers carry: statistics
   (`p = 0.004`, `95% CI [0.81, 0.85]`), abbreviations (`et al.`, `approx.`, `Fig.`, `i.e.`), author initials, a
   markdown table, a bulleted list, a URL with dots, and a reference list. A companion source document contains one
   passage of it **verbatim** and a genuine **paraphrase** of another, so tests can assert matches are *found* —
   ADR-0028's symptom was silence, and silence is only visible against an expected match.
2. **`flowed()` and `wrapped()` are generated from one source** with stdlib `textwrap`. "Same prose, two layouts"
   is then a structural guarantee rather than something a maintainer must keep true by hand — which is exactly
   what ADR-0028 violated. Prose is wrapped; tables and lists are not, because authors do not wrap those either.
3. **The invariant is sentence-level, not byte-level.** Wrapping may legitimately leave a newline *between* two
   sentences, and that is harmless because the splitter ends a sentence on `\n` as it does on `.`. Asserting byte
   equality would have been a false bar; asserting the sentences and the whitespace-collapsed prose is the real one.
4. **A network-gated test parses a real arXiv PDF** (`PRISM_NETWORK_TESTS=1`, run in CI's e2e job). Every other
   parser test builds its fixture with the same library the parser uses, so it shares its assumptions; ADR-0028 was
   found only by pointing the parser at a real paper. A fetch failure **skips rather than fails** — the subject is
   our parser, not arXiv's uptime, and a build reddened by someone else's rate limiter trains people to ignore it.
**The two bugs it found immediately:**
* **A line wrapping after a semicolon stayed split.** `;` and `:` were in the "already ended a sentence" lookbehind,
  but neither ends a sentence. Academic prose is full of semicolons and wrapping is blind to them. Measured on the
  fixture, holding everything else constant: wrapping alone broke the statistics sentence into **three fragments**,
  embedded as three unrelated pieces instead of one sentence. ADR-0028's bug in a narrower disguise.
* **`## References` was not recognised as a bibliography heading.** The regex allowed no markdown markers, and
  `.md` is an accepted upload type — so a markdown manuscript's entire reference list was matched against. That is
  the precise false-positive source the exclusion exists to prevent, since bibliographies repeat across papers by
  design.
**Consequences:** `_unwrap` was rewritten from a regex to a small explicit function. The rule is now **join unless
the previous line ended a sentence, or either side is structural** (heading, list item, table row, blockquote, code
fence). The old rule additionally required the continuation to begin `[a-z0-9(]` as a proxy for "not structural";
that proxy rejected real continuations beginning with a capital (`described by` / `Smith et al.`), an operator
(`p` / `= 0.004`), a quote, or a bracketed citation — and every rejection put a newline back into the middle of a
sentence. Structure is now excluded by naming structure rather than by guessing at its opposite.
**Known limitation, recorded rather than hidden:** a line ending in an abbreviation's period (`… Wang et al.` at a
line break) still reads as a sentence end during unwrapping, because at that layer `.` is genuinely ambiguous. The
splitter knows better but runs afterwards, by which point a newline is absolute to it.

## ADR-0034 — The public demo had no backend; host it as a Vercel container and let one request carry a check
**Status:** Accepted (2026-11-06)
**Context:** The frontend has been deployed to Vercel (`p-r-i-s-m-psi.vercel.app`) from `main` on every push since
the hackathon, with Root Directory `frontend/` and no build step. The backend was never deployed anywhere since the
re-architecture (ADR-0018/0019): the page calls its own origin for `/api/v1/check`, and Vercel answers **404**. Measured
in a headless browser against production on 2026-11-06: every check failed in ~9 s with *"Check failed (404)."* The
old Render service (`p-r-i-s-m.onrender.com`) is still up but serves the **deleted** stylometric engine
(`/api/analyze`, `/api/cluster`, …), which this frontend cannot talk to and should not. The VPS runbook (W6) still
needs a VPS nobody has bought. Hugging Face **Docker** Spaces now require a paid plan for personal accounts, and
Render's free tier (512 MB) cannot hold torch plus the 470 MB bi-encoder.
**Decision:**
1. **Host the API on the Vercel Container Runtime** as its own project (`prism-api`, Root Directory `backend/`,
   `backend/Dockerfile.vercel`), on the same Hobby account as the frontend. Hobby gives 2 GB / 1 vCPU, a 300 s
   request ceiling and a 4.5 MB request body, and scales to zero after 5 minutes idle. The image is the VPS image with
   only the platform-forced differences (port from `$PORT`, one torch thread, body caps just under 4.5 MB,
   proxy-trusted client IPs); `tests/test_deploy_config.py` pins the parts that would drift silently.
2. **One request carries a check.** On a scale-to-zero host nothing is guaranteed to run after a response has gone,
   and the next request may reach another instance whose in-memory job store is empty — so "202, then poll" is
   unsound there. `POST /api/v1/check?wait=true` holds the request open (up to `PRISM_MAX_WAIT_SECONDS`, 240 s) and
   answers **200 with exactly the body `GET /check/{id}` would**. Past the budget it falls back to 202 + polling.
   The work still goes through the bounded executor, so the queue cap and its 503 are unchanged; the wait is
   shielded so a client disconnect cannot cancel a still-queued job and strand it as `queued`. Without `wait`
   nothing changes, and the VPS deploy works either way. The frontend always sends `wait=true`.
3. **The API says what it accepts.** `/health` now carries `limits` (file, request, reference count, wait budget)
   and `docs_url`. The frontend loads them on page load and refuses an oversized upload *before* sending it — a
   platform 413 has no JSON detail. The same ping starts a cold container while the visitor is still choosing
   files, and a status line under the button says, honestly, when the checker is waking up.
4. **The frontend gets the API origin at build time.** `frontend/scripts/vercel-build.mjs` copies the site into
   `dist/` and writes `PRISM_API_BASE` into `<meta name="prism-api-base">`; it **fails the build** if run on Vercel
   without it, because shipping without it is precisely this bug. The checked-in page keeps the meta empty, so
   local development, the E2E suite and the single-origin VPS deploy are untouched. Cross-origin calls go straight
   to the API (CORS via `PRISM_ALLOWED_ORIGINS`) rather than through a Vercel rewrite, whose proxy cuts at 120 s.
5. **API docs are opt-in in prod** (`PRISM_DOCS_ENABLED`); the demo turns them on and the header's "API" link
   hides itself when `/health` reports `docs_url: null` instead of linking to a 404.
**Consequences:** The demo is free and needs no second account, at the cost of a cold start (container + model)
after five idle minutes, a **4 MB** upload cap, and Hobby's monthly CPU allowance. Job state is still per-instance:
a before/after re-check whose earlier job lives on a different instance loses the comparison (the frontend retries
without `compare_to` rather than failing the check). Setting `PRISM_DATABASE_URL` (ADR-0029) fixes that if it
matters. **This is a demo host, not the W6 production target**: rerank latency and the confidence cutoff are still
to be measured on the VPS, and nothing here changes a threshold or a model. The Render service should be suspended
by its owner — it is a live public endpoint for an engine this project deleted for being near-noise.
