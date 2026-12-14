# Evaluation

How P.R.I.S.M.'s detection quality is measured, what the numbers mean, and what they do not cover.
The full measurement history, including the results that went badly, is in [`PROGRESS.md`](PROGRESS.md);
the decisions they drove are in [`DECISIONS.md`](DECISIONS.md).

## What is measured

The **paraphrase scorer** (bi-encoder `paraphrase-multilingual-MiniLM-L12-v2`, cosine similarity) is scored on
public sentence-pair datasets, validation splits:

| dataset | pairs | what a "positive" is | why it is useful here |
|---|---|---|---|
| STS-B | 1,221 | graded semantic similarity, binarised | clean, well-posed paraphrase signal |
| QQP | 3,000 (sampled) | duplicate Quora questions | many same-topic negatives |
| MRPC | 408 | news-sentence paraphrase | hard same-topic negatives (closest to the ESL / boilerplate risk) |
| PAWS | 2,000 | adversarial word-order swaps | stress test only, not gated (see below) |

Verbatim matching is exact (k-gram anchoring) and is covered by unit tests, not by this benchmark.

## Results at the confident cutoff (0.78)

From the CI benchmark job on `main` (run 42264662256, 2026-11-06), produced by
`python -m eval.run_pairs stsb mrpc qqp --gate`:

| dataset | precision | recall | false-positive rate | CI gate (`backend/eval/gates.json`) |
|---|---|---|---|---|
| STS-B | 0.719 | 0.901 | 0.097 | recall ≥ 0.86, FPR ≤ 0.12 |
| QQP | 0.644 | 0.856 | 0.257 | recall ≥ 0.81, FPR ≤ 0.28 |
| MRPC | 0.793 | 0.785 | 0.442 | recall ≥ 0.74, FPR ≤ 0.47 |

At the reporting floor (0.66) the same run gives FPR 0.234 (STS-B), 0.451 (QQP) and 0.643 (MRPC). That is why
matches between 0.66 and the confident cutoff are shown as **"Needs review"**, not as confirmed copies (ADR-0017).

**PAWS** is reported but not gated. The mean score of its positives (0.981) and negatives (0.974) differ by
0.007, so no bi-encoder threshold separates them. PAWS also tests semantic equivalence, while plagiarism asks
about derivation, so it is partly the wrong task (`docs/PROGRESS.md`, W3/W4 section).

**Cross-encoder rerank (opt-in, off by default).** `cross-encoder/stsb-roberta-base` cut MRPC's FPR at 0.66
from 0.643 to 0.403 (`docs/PROGRESS.md`, `backend/training/README.md`). It costs one forward pass per borderline
pair on CPU, so it stays off until latency is measured on the target host.

## What the gates are

`backend/eval/gates.json` holds regression tripwires, set from the 2026-08-30 baseline with a small margin
(recall −0.04, FPR +0.02). They stop a model or threshold change from silently making things worse. They are
**not** quality targets.

## Caveats

- **Pairwise, not end-to-end.** The benchmark scores sentence pairs. The product takes the *maximum* similarity
  over every source sentence, which pushes the top score for unrelated text upward as the corpus grows. The
  confident cutoff therefore rises with corpus size (`0.78 + 0.06·log10(N/500)`, capped at 0.92; ADR-0024). The
  probe behind that formula was later found to be partly contaminated and to give upper bounds (ADR-0025), and
  which sentences are compared mattered more than how many. The cutoff has not yet been refit against
  really-retrieved corpora.
- **No document-level benchmark on real manuscripts yet.** There is no public, licensed set of real stitched
  manuscripts with span-level labels that this project uses. The E2E fixtures in `e2e/fixtures/` are small
  hand-written texts that check the pipeline works, not how accurate it is.
- **English-heavy.** The four datasets are English. Translated detection is exercised by tests and an E2E spec
  (FR→EN), not benchmarked.

## The synthetic smoke test (not an accuracy claim)

`backend/scripts/eval_matcher.py` runs the full matcher over 32 hand-written cases (`scripts/eval_data.json`,
17 positives, 15 negatives). It reports precision 1.00, recall 0.765, FPR 0.00
(`scripts/eval_matcher_results.json`). Its negatives never come near the decision boundary: its FPR is 0.000 at
every threshold from 0.66 to 0.82. So the precision and FPR are artifacts of easy negatives and are **not**
quoted as evidence of accuracy. It stays in CI as a fast, offline check that the matcher still runs and still
catches obvious copies.

The first, 12-case version of this set (2026-08-21, `docs/PROGRESS.md`) reported precision 1.00, recall 0.86
(6 of 7 positives) and FPR 0.00. That number appeared in an earlier README. It is superseded for the same
reason: 7 positives and hand-written negatives cannot support an accuracy claim.

## Reproduce

```bash
cd backend
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-eval.txt
python -m eval.fetch_datasets stsb mrpc
python -m eval.fetch_datasets qqp --limit 3000
python -m eval.run_pairs stsb mrpc qqp --gate     # non-zero exit if a gate fails
python scripts/eval_matcher.py                    # synthetic smoke test
```

Results are written to `backend/eval/results/` (git-ignored); CI uploads them as the `benchmark-results` artifact.
