<h1 align="center">PRISM Kiosk — An IoT Project</h1>

<p align="center"><b>An IoT-enabled academic document screening kiosk that combines RFID-based student check-in, document capture, OCR and originality checking.</b><br>Built around the P.R.I.S.M. originality-checking engine; results are advisory and require human review.</p>

<p align="center"><b>PRISM</b> stands for the original project name; <b>PRISM Kiosk</b> is its IoT-enabled kiosk implementation.</p>

<!-- Original project description follows. -->
<p align="center"><b>An originality checker that finds copied, paraphrased and translated passages in a manuscript and links each one to the source it came from.</b><br>Every match carries a confidence label, and the paraphrase scorer's recall and false-positive rate are measured on public datasets and gated in CI.</p>

<p align="center"><a href="https://p-r-i-s-m-psi.vercel.app">Live demo</a> · <a href="#how-it-works">How it works</a> · <a href="#results">Results</a> · <a href="#quickstart">Quickstart</a></p>

<p align="center">
  <a href="https://github.com/HarshalAndhale9657/P.R.I.S.M/actions/workflows/ci.yml"><img src="https://github.com/HarshalAndhale9657/P.R.I.S.M/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue" alt="License: PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center"><img src="docs/assets/results-compare.png" width="900" alt="P.R.I.S.M. results view: the manuscript with a verbatim passage (red) and a paraphrase (orange) highlighted, and a side-by-side comparison with the matched reference and the suggested fix"></p>

## What it does

- **Finds three kinds of reuse.** Verbatim copies (8+ matching words, exact character spans on both sides),
  paraphrases (sentence-embedding similarity) and translations (a multilingual model plus language detection,
  labelled with the language pair, e.g. FR→EN).
- **Attributes each match to a source.** Sources are the references you upload (PDF, TXT or Markdown) and,
  optionally, open-access papers found through OpenAlex and arXiv. A paper is matched on its full text when an
  open-access PDF exists, otherwise on its abstract, and the report says which.
- **Says how sure it is.** Every paraphrase or translated match is labelled `confident` or `needs review`. The
  bar for `confident` rises with the size of the source corpus, because a bigger corpus gives unrelated text more
  chances to score high.
- **Suggests the honest fix.** Rule-based triage looks for quotation marks and nearby citation markers and labels
  each flag, e.g. *word-for-word, not cited* → quote and cite. It never suggests rewording to get past a detector;
  a test enforces that.
- **Produces a report.** A risk band (*fix before submitting*, *worth a look*, *nothing flagged*), a checklist,
  a coverage statement, and a downloadable HTML report. Re-checking an edited draft shows what was resolved.

<p align="center">
  <img src="docs/assets/results-summary.png" width="440" alt="Results summary: overall similarity, verbatim and paraphrase share, and the list of passages to fix">
  <img src="docs/assets/translated-match.png" width="440" alt="A French source matched to an English sentence, labelled Translated FR→EN">
</p>
<p align="center"><sub>Live demo, run on the repo's E2E fixtures (<code>e2e/fixtures/</code>): left, a verbatim and a paraphrase match; right, a French source matched to an English sentence.</sub></p>

## Results

The paraphrase scorer (`paraphrase-multilingual-MiniLM-L12-v2`, cosine similarity) on public sentence-pair
datasets, validation splits, at the `confident` cutoff of 0.78. Numbers are from the CI benchmark job on `main`
(2026-11-06), produced by [`backend/eval/run_pairs.py`](backend/eval/run_pairs.py).

| dataset | pairs | recall | false-positive rate | CI gate ([`gates.json`](backend/eval/gates.json)) |
|---|---|---|---|---|
| STS-B | 1,221 | 0.90 | 0.10 | recall ≥ 0.86, FPR ≤ 0.12 |
| QQP (sampled) | 3,000 | 0.86 | 0.26 | recall ≥ 0.81, FPR ≤ 0.28 |
| MRPC | 408 | 0.79 | 0.44 | recall ≥ 0.74, FPR ≤ 0.47 |

How to read this:

- These are **sentence-pair** scores for the paraphrase step alone, not document-level accuracy on real
  manuscripts. No such benchmark exists in this repo yet.
- Same-topic sentences are the real weakness: on MRPC, 44% of non-paraphrase pairs clear the `confident` cutoff.
  The *needs review* band (0.66–0.78) absorbs part of this; neither label is a verdict, and the UI says so.
- The gates are regression tripwires set just below the measured baseline, not quality targets.
- PAWS (adversarial word-order swaps) is reported but not gated: no bi-encoder threshold separates it.
- Verbatim matching is exact and is covered by unit tests, not by this table.

A 32-case hand-written smoke test ([`scripts/eval_matcher.py`](backend/scripts/eval_matcher.py)) shows
precision 1.00 / FPR 0.00. Those numbers come from easy negatives and are not an accuracy claim. Details,
caveats and how to reproduce: [`docs/EVALUATION.md`](docs/EVALUATION.md).

## How it works

```mermaid
flowchart LR
    U["Manuscript +<br/>references"] -->|"POST /api/v1/check"| P["Parse"]
    P --> R["Retrieve<br/>(optional)"]
    R --> M["Match"]
    M --> RR["Rerank<br/>(opt-in)"]
    RR --> T["Localize +<br/>triage"]
    T --> O["Report"]
    S[("OpenAlex<br/>arXiv")] -.-> R
    E["MiniLM<br/>embeddings"] -.-> M
```

1. **Parse.** PDFs are read with PyMuPDF; running headers, page numbers and the reference list are removed.
   Hard-wrapped plain text is re-joined into sentences.
2. **Retrieve (optional).** Key passages are sent as queries to OpenAlex and arXiv (and Semantic Scholar when an
   API key is set). Open-access PDFs are fetched for the most relevant hits, with size caps and private-network
   addresses refused.
3. **Match.** Verbatim: 5-word anchors in an index over all sources, extended greedily. Paraphrase: each sentence
   is embedded and compared with every source sentence; at or above 0.66 it is reported, at or above the
   cutoff (0.78, scaled up for large corpora) it is `confident`. A different language on each side makes it
   `translated`. A paraphrase whose numbers disagree with its source's drops to `needs review`.
4. **Rerank (opt-in, off by default).** A cross-encoder re-scores borderline pairs. It cut MRPC's FPR at 0.66 from
   0.64 to 0.40, but costs one CPU forward pass per pair.
5. **Localize and triage.** Each match gets its paragraph and page, then a fix type from deterministic rules.
   An optional LLM step (`gpt-4o-mini`) can rephrase the fix text; its output is filtered, and it is off by
   default and on the demo.
6. **Report.** The risk band, checklist, coverage statement and, for a re-check, a before/after diff.

The FastAPI service runs each check on a bounded executor. Jobs live in memory for 30 minutes and are then
purged; worst-case memory is bounded by queue size × request size. More in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Quickstart

**Live demo:** [p-r-i-s-m-psi.vercel.app](https://p-r-i-s-m-psi.vercel.app). It runs on a scale-to-zero host, so
the first check after an idle spell includes a cold start of up to a minute. Uploads are capped at 4 MB per check.

**Prerequisites:** Python 3.12. The install pulls CPU-only PyTorch, and the first check downloads the ~470 MB
embedding model. Node 20 only for the browser tests.

```bash
cd backend
python -m venv venv
source venv/bin/activate                     # Windows: venv\Scripts\activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-dev.txt
uvicorn main:app --port 8000                 # API; OpenAPI docs at http://127.0.0.1:8000/docs

# second terminal
cd frontend
python _serve.py 3000                        # http://127.0.0.1:3000 (talks to :8000 on localhost)
```

Or run the production image: `docker build -t prism-backend backend && docker run -p 8000:8000 -e PRISM_ALLOWED_ORIGINS=http://127.0.0.1:3000 prism-backend`.

Configuration is through `PRISM_*` environment variables; every one is optional. Full list:
[`backend/.env.example`](backend/.env.example), source of truth [`backend/app/settings.py`](backend/app/settings.py).

| variable | default | purpose |
|---|---|---|
| `PRISM_ALLOWED_ORIGINS` | local dev origins (`:3000`, `:5173`) | CORS allow-list for the frontend |
| `PRISM_ACADEMIC_ENABLED` | `true` | allow the OpenAlex / arXiv search option |
| `PRISM_CONTACT_EMAIL` | empty | sent in the User-Agent to OpenAlex and arXiv; set it in production |
| `PRISM_S2_API_KEY` | empty | enables Semantic Scholar as a third source |
| `PRISM_RERANK` | `false` | cross-encoder rerank of borderline matches |
| `PRISM_DATABASE_URL` | empty | Postgres job store; unset means in-memory |
| `PRISM_AUTH_JWT_SECRET` / `PRISM_AUTH_JWKS_URL` | empty | verify Supabase JWTs; unset means anonymous |
| `PRISM_COACH_ENABLED` + `PRISM_OPENAI_API_KEY` | `false` / empty | LLM-phrased fix suggestions |

**Tests** (from `backend/`):

```bash
ruff check .
pytest                          # offline; model, Postgres and network tests skip when unavailable
python scripts/eval_matcher.py  # synthetic smoke test
```

The public-dataset benchmark and browser tests are in [`docs/EVALUATION.md`](docs/EVALUATION.md) and
[`e2e/`](e2e/).

## Project structure

```
backend/
  app/          FastAPI app: settings, response schemas, auth, rate limit, routers
  worker/       bounded executor, job stores (memory / Postgres), runner
  pipeline/     parse → retrieve → match → rerank → localize → triage → coach
  services/     matcher, document parser, academic search, OA full-text fetcher, triage, report
  modelhub/     model registry (bi-encoder, cross-encoders)
  eval/         public-dataset benchmark harness and CI gates
  scripts/      synthetic smoke test, Postgres test runner
  training/     cross-encoder fine-tune kit (not run yet)
  tests/        pytest suite
frontend/       static page, vanilla JS, no build step
e2e/            Playwright browser tests and fixtures
deploy/         Docker Compose + Caddy runbook, Vercel notes
docs/           architecture, evaluation, decision records (ADRs), progress log
research/       v1 (stylometric) record: audit, diagnostic, results
```

## Tech stack

**Backend:** Python 3.12, FastAPI, Pydantic · **Matching:** sentence-transformers (multilingual MiniLM
bi-encoder, optional cross-encoder), scikit-learn (cosine, TF-IDF), langdetect · **Parsing:** PyMuPDF ·
**Sources:** OpenAlex, arXiv, Semantic Scholar APIs · **Optional:** PostgreSQL (psycopg), Supabase JWT (PyJWT),
OpenAI API · **Frontend:** vanilla JS · **Infra:** Docker, GitHub Actions, Playwright, Vercel

## Limitations

- **Coverage.** It checks only your uploaded references and open-access academic sources. It does not search the
  web, subscription databases or student-paper repositories, so a clean result is not a pass elsewhere.
- **Same-topic false positives.** The bi-encoder scores independently written, same-topic sentences high (MRPC
  FPR 0.44 at the cutoff). The `needs review` band reduces the harm; it does not remove the error.
- **No document-level benchmark.** The numbers above are sentence-pair scores. The corpus-size cutoff has not been
  refit against really retrieved corpora.
- **Large corpora.** Above 6,000 source sentences a TF-IDF pre-filter picks which ones are embedded; paraphrases
  sharing almost no words with the original can be missed.
- **Triage is pattern-based.** It sees citation markers near a passage, not a citation elsewhere in the paper, and
  cannot detect self-reuse.
- **Not implemented in the original web upload flow:** OCR for scanned PDFs; the optional Kiosk extension adds single-page image OCR, but does not yet OCR multi-page scanned PDFs. AI-generated-text detection is also deferred.
- **Demo.** In-memory jobs, 4 MB uploads, cold starts. Academic mode took about 90 s for a two-paragraph paper
  on the demo host ([`deploy/VERCEL.md`](deploy/VERCEL.md)). Rerank, accounts and LLM coaching are implemented
  but off there.

## History

- **v1 (April–June 2026, team hackathon project):** a stylometric authorship-change detector (spaCy features,
  HDBSCAN clustering, a GPT-4o reasoning layer). On 395 documents, mostly a sample of the PAN 2023 style-change
  corpus, its best boundary F1 was **0.397**, against 0.374 for a plain MiniLM-embedding baseline and 0.055 for
  random ([`evaluation_results.json`](research/results/evaluation/evaluation_results.json)). The stylometric
  features added about 0.02 F1: near noise ([diagnostic](research/legacy_prism_diagnostic.md),
  [audit](research/HONEST_AUDIT.md)).
- **August 2026:** rebuilt around source attribution (ADR-0001). The README marked the v1 performance claims as
  superseded; the v1 engine was deleted in September (ADR-0018) and remains in git history.
- **v2's own first benchmark** was a small hand-written set with perfect precision. Public data showed its negatives
  were too easy, so it was demoted to a smoke test, and a `confident` cutoff of 0.78 was added above the 0.66
  reporting floor (ADR-0017).

Decision records: [`docs/DECISIONS.md`](docs/DECISIONS.md). Session log with every measurement:
[`docs/PROGRESS.md`](docs/PROGRESS.md).

## Team

v1 was built by a team; v2 (40 commits, August–November 2026) is by Harshal Andhale.

- [@HarshalAndhale9657](https://github.com/HarshalAndhale9657) (Harshal Andhale): 74 of 99 commits on `main`. In
  v1, the spaCy feature extractor, HDBSCAN clustering and GPT-4o report layer. All of v2: matcher, pipeline, API,
  worker, evaluation harness, CI, frontend, deployment.
- [@vedantsable56](https://github.com/vedantsable56): v1 scaffolding, FastAPI upload endpoint, semantic source
  tracing, first README.
- [@AT512-dev](https://github.com/AT512-dev): v1 HDBSCAN small-sample fallback, GPT-4o reasoning layer and
  pipeline hardening.
- [@ThatAnacondaGuy](https://github.com/ThatAnacondaGuy): v1 PDF parser.
- [@aryaachalkar](https://github.com/aryaachalkar): v1 citation extraction and temporal-anomaly checks.
- Chetana Phalke (commits not linked to a GitHub account): v1 frontend (upload page, charts, report dashboard).
  Parts of the current page layout and CSS come from this work.

## License

[PolyForm Noncommercial 1.0.0](LICENSE): free for personal, research, teaching and other noncommercial use, with
the [`NOTICE`](NOTICE) kept. Commercial use, including running it as a hosted or paid service, needs a separate
licence. GitHub's licence detector does not recognise PolyForm, so the repo sidebar does not label it.

## PRISM Kiosk (IoT extension)

The optional **PRISM Kiosk** adds RFID student check-in, ESP32 button events, MQTT device communication, host-side camera capture, OCR intake and a kiosk activity dashboard. It reuses the same `CheckRunner` and originality pipeline as the original web application; the matcher itself is not replaced. The ESP32 sends card IDs and device telemetry only—the manuscript image stays on the backend host and OCR is performed in memory.

- **Kiosk dashboard:** `/kiosk.html` (serve `frontend/` as in Quickstart).
- **Setup, wiring, MQTT topics, firmware flashing and simulator:** [`docs/PRISM_KIOSK_SETUP.md`](docs/PRISM_KIOSK_SETUP.md).
- **ESP32 sketch:** [`firmware/esp32_prism_kiosk/esp32_prism_kiosk.ino`](firmware/esp32_prism_kiosk/esp32_prism_kiosk.ino).
- **No-hardware MQTT simulator:** [`tools/kiosk_simulator.py`](tools/kiosk_simulator.py).
- **Test record:** [`docs/KIOSK_TEST_REPORT.md`](docs/KIOSK_TEST_REPORT.md).

Kiosk mode is opt-in (`PRISM_KIOSK_ENABLED=true`) so existing deployments remain unchanged. Install `backend/requirements-kiosk.txt`, install the Tesseract executable, configure a secured Mosquitto broker and set a strong `PRISM_KIOSK_ENROLLMENT_TOKEN`. OCR may misread text; all similarity flags are advisory and require human review. The repository's PolyForm Noncommercial license remains in force.
