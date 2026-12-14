# Architecture

Engineering notes for P.R.I.S.M.'s backend and pipeline. The README has the short version; the reasoning behind
each choice is in [`DECISIONS.md`](DECISIONS.md) (ADR numbers below).

## Request flow

```
frontend/ (static page, vanilla JS)
   │  POST /api/v1/check            202 + job_id, then GET /api/v1/check/{id}
   │  POST /api/v1/check?wait=true  200 + result (used on the scale-to-zero demo host, ADR-0034)
   ▼
app/       FastAPI: settings · schemas · auth (optional) · per-IP rate limit · request-id · body-size guard · health
   ▼
worker/    bounded executor · job store (in-memory TTL, or Postgres) · result cache · runner
   ▼
pipeline/  parse → retrieve → match → rerank (opt-in) → localize → triage → coach (opt-in)
   │          │          │
   │          │          └─ services/plagiarism_matcher.py   verbatim + paraphrase + translated
   │          └──────────── services/academic_corpus.py      OpenAlex + arXiv (+ Semantic Scholar with a key)
   │                        services/fulltext.py             open-access PDF fetcher
   └─────────────────────── services/document_parser.py      PDF (PyMuPDF) / TXT / Markdown
                            then runner: services/report.py  risk band, checklist, before/after re-check
```

API surface: `POST /api/v1/check`, `GET /api/v1/check/{id}`, `GET /health`, `GET /health/ready`, plus `/docs`
(OpenAPI) outside production. Response models are in `backend/app/schemas.py`.

## Optional IoT kiosk adapter

The kiosk is a separate, opt-in adapter (`PRISM_KIOSK_ENABLED=true`) that calls the same `CheckRunner` used by `/api/v1/check`; it does not fork or replace the matcher.

```text
ESP32 (MFRC522 + button + OLED) ⇄ Mosquitto ⇄ backend/kiosk/mqtt_service.py
                                                   │
USB webcam → OpenCV/Tesseract OCR → KioskService → CheckRunner → original pipeline
                                                   │
                                           SQLite kiosk records
                                                   │
                                      frontend/kiosk.html dashboard
```

MQTT topics are namespaced by device (`prism/device/{device_id}/{event}`). The ESP32 publishes RFID/button/status/heartbeat events and receives command/progress/result notifications. Manuscript images remain on the backend host and are OCR-processed in memory. The kiosk SQLite store omits the full extracted manuscript and parser offsets, retains review evidence, and purges scan/result/event rows older than `PRISM_KIOSK_RETENTION_DAYS` (30 days by default). Student/device registrations remain until administratively removed. Enrollment, manual uploads and scan-history APIs require `X-Kiosk-Admin-Key`. Hardware setup and known limitations are documented in [`PRISM_KIOSK_SETUP.md`](PRISM_KIOSK_SETUP.md).

## Pipeline stages

| stage | what it does | source |
|---|---|---|
| parse | PDF via PyMuPDF; TXT/MD unwrapped so hard-wrapped lines become sentences again (ADR-0028). Keeps every block with real words, strips running headers/footers and page numbers, excludes and reports the reference list, enforces page and character caps. | `services/document_parser.py` |
| retrieve | Optional academic search: OpenAlex and arXiv by default, Semantic Scholar only when `PRISM_S2_API_KEY` is set. For the most relevant candidates with an open-access PDF, the full text is fetched and matched; otherwise the abstract. Every source is labelled *full text* or *abstract only*. | `services/academic_corpus.py`, `services/fulltext.py` |
| match | Verbatim, paraphrase and translated matching (below). | `services/plagiarism_matcher.py` |
| rerank | Opt-in (`PRISM_RERANK=true`). Cross-encoder re-scores borderline semantic matches (similarity 0.60–0.92, at most 200 pairs) and re-decides their confidence. Fails soft. | `pipeline/stages.py` |
| localize | Maps each match to its paragraph and page. | `pipeline/stages.py` |
| triage | Deterministic rules (quotation marks, a citation marker nearby, confidence band, cross-source repetition) assign each match a fix type, e.g. *word-for-word, not cited* or *cited paraphrase*. No model involved. | `services/triage.py` |
| coach | Opt-in (`PRISM_COACH_ENABLED` + `PRISM_OPENAI_API_KEY`, default model `gpt-4o-mini`). A model phrases the fix for at most 3 flags per check; the output is post-filtered so it can never return 8-word copies of the source or detector-evasion advice. Only the flagged passage and the source excerpt are sent. Off on the public demo. | `services/coach.py` |

The runner then builds the report: a risk band (*fix before submitting / worth a look / nothing flagged*, never
"pass"), a checklist, and, if `compare_to` names an earlier job, a before/after diff (ADR-0032).

## Matching

- **Verbatim.** Case-, accent- and punctuation-insensitive tokens; 5-gram anchors in a combined index over all
  sources, greedily extended; a match needs at least 8 contiguous words. Exact character spans on both sides.
  Always reported as `confident`.
- **Paraphrase.** Sentences are split with decimals, abbreviations and initials kept intact (ADR-0026), embedded
  with `paraphrase-multilingual-MiniLM-L12-v2`, and each document sentence takes its best-scoring source sentence
  by cosine similarity. Reporting floor 0.66; `confident` at or above the cutoff (0.78 base), `review` below it.
  Sentences already covered by a verbatim match are skipped.
- **Translated.** The same paraphrase path; a match is relabelled `translated` when `langdetect` finds different
  languages on the two sides (the model is multilingual).
- **Corpus-size scaling.** Because each sentence takes a maximum over every source sentence, a larger corpus means
  higher top scores for unrelated text. The cutoff becomes `0.78 + 0.06·log10(N/500)` for N > 500 source
  sentences, capped at 0.92 (ADR-0024; see ADR-0025 for why the measurement is an upper bound). Raising it can
  only move a match from `confident` to `review`; nothing is hidden.
- **Numeric guard.** A confident paraphrase whose figures disagree with its source (≤ 20% shared numbers) is moved
  to `review` (ADR-0026). Not applied to translated matches.
- **Budget.** Above 6,000 source sentences, the ones most lexically similar (TF-IDF) to the document are kept and
  the report says so; paraphrases with almost no shared words can then be missed.
- **Embedding cache.** Source-sentence embeddings are cached by (model, text), so a re-check after edits is about
  6× faster (ADR-0023).

## Operational properties

- **Bounded memory.** Worst-case upload memory is `max_pending_jobs × max_request_bytes`. A full queue answers
  `503` with `Retry-After`; a client over its submission budget gets `429`.
- **Ephemeral by default.** Manuscripts live in process memory for `PRISM_JOB_TTL_SECONDS` (30 min) and are then
  purged. With `PRISM_DATABASE_URL` set, job state goes to Postgres instead (ADR-0029); the same contract tests
  run against both stores, and CI runs them against a real Postgres.
- **Optional accounts.** With `PRISM_AUTH_JWT_SECRET` or `PRISM_AUTH_JWKS_URL`, Supabase-issued JWTs are verified;
  jobs are owned (another user's job is a 404), and a per-user quota answers 402 when exceeded (ADR-0030). Not
  enabled on the public demo.
- **Observable.** `X-Request-ID` in and out, `request_id`/`job_id` on every log line, per-stage `timings_ms` in
  every result, `/health` and `/health/ready` (503 until the model is loaded), optional Sentry.
- **Self-describing results.** Every result carries an `engine` block (model, both thresholds, the cutoff actually
  applied, rerank, coverage statement), so the UI and report describe the method from data.
- **Injected collaborators.** The matcher and the search function are injected into the pipeline, so tests and
  the eval harness run the same code the API runs.

## Deployment

- **Public demo (Vercel).** Static `frontend/` plus the API as a container (`backend/Dockerfile.vercel`) that
  scales to zero. Uploads capped at 4 MB per check; first request after an idle spell includes a cold start.
  Measured timings are in [`deploy/VERCEL.md`](../deploy/VERCEL.md).
- **Single VPS (runbook, not yet deployed).** Docker Compose + Caddy, [`deploy/README.md`](../deploy/README.md).
- **Image.** `backend/Dockerfile`: multi-stage, CPU-only torch, non-root user, health check on `/health/ready`.
  CI builds it, starts it and waits for readiness on every push.

## CI (`.github/workflows/ci.yml`)

| job | what it runs |
|---|---|
| Backend | `ruff check .`, `pytest` with an 80% coverage floor against a Postgres service, the synthetic matcher smoke test, and a parser test against a real arXiv PDF (skips if unreachable) |
| Docker | builds the production image, waits for `/health/ready`, checks it runs as non-root |
| Browser E2E | Playwright: verbatim + paraphrase and translated (FR→EN) checks through the real page and API |
| Benchmark gate | `python -m eval.run_pairs stsb mrpc qqp --gate` (see [`EVALUATION.md`](EVALUATION.md)) |
| Frontend | `node --check` on every JS file |
| Dependency audit | `pip-audit --strict` on the pinned lockfile |
