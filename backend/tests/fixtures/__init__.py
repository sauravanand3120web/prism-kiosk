"""
Realistic manuscript fixtures (ADR-0033)
========================================
Two silent bugs in one day — ADR-0026 (the splitter truncated any sentence containing a
decimal and **dropped the remainder**) and ADR-0028 (hard-wrapped `.txt`/`.md` was compared
line by line, taking a wrapped paragraph from 0 matches to 2 at 0.875) — both sat between
the user's text and the encoder, and **both survived a fully green suite**. They survived
because every fixture in it was clean, unwrapped, one-sentence-per-line prose with no
decimals, no abbreviations, no tables and no citations. Nothing in the suite looked like
something a person would actually upload.

This module is the antidote. `MANUSCRIPT_BLOCKS` is one canonical manuscript carrying the
things real papers carry:

  * statistics with decimals — ``p = 0.004``, ``F1 of 0.83``, ``95% CI [0.81, 0.85]``
  * abbreviations that end in a period — ``et al.``, ``approx.``, ``Fig.``, ``e.g.``
  * author initials — ``J. R. Firth``
  * a markdown table and a bulleted list, which must not be reflowed into prose
  * a URL containing dots
  * a reference list, which the parser is meant to exclude *and report*

`flowed()` and `wrapped()` render **the same prose** two ways: as one long line per
paragraph, and hard-wrapped at 72 columns the way an author's editor would leave it. They
are generated from one source with stdlib ``textwrap``, so "same prose" is a structural
guarantee rather than something a maintainer has to keep true by hand — which is precisely
the property ADR-0028 violated. Prose is wrapped; tables and lists are not, because authors
do not wrap those either, and the parser has to leave their line structure alone.

`SOURCE_BLOCKS` is a companion source document: it contains one passage of the manuscript
**verbatim** and a genuine **paraphrase** of another, so a test can assert that matches are
actually found — the failure ADR-0028 produced was silence, and silence is only visible
against an expected match.
"""
from __future__ import annotations

import textwrap
from typing import List, Tuple

WRAP_COLUMNS = 72

# (kind, text) — "prose" is reflowable; "block" keeps its own line structure (tables, lists).
Block = Tuple[str, str]

MANUSCRIPT_BLOCKS: List[Block] = [
    ("block", "# Detecting Reused Text Without Accusing the Author"),
    ("prose",
     "Automatic detection of reused text is now a routine gate in academic publishing, and most "
     "production systems still rest on lexical overlap. Tools of this kind report similarity as a "
     "percentage of matched words, which is cheap to compute and easy to misread."),
    ("prose",
     "Wang et al. (2021) report that lexical methods recover only 41.3% of paraphrased passages, "
     "against 94.7% of verbatim ones. The gap widens for translated reuse, where recall fell below "
     "0.12 in every system they evaluated (see Fig. 2)."),
    # Reproduced verbatim in SOURCE_BLOCKS — the anchor for the verbatim assertion.
    ("prose",
     "Sentence embeddings capture semantic similarity that survives paraphrasing, but they are "
     "insensitive to the word order and factual detail that distinguish a genuine restatement from "
     "an unrelated sentence on the same topic."),
    ("block", "## Method"),
    ("prose",
     "We evaluated three configurations on a held-out set of 2,480 sentence pairs. The bi-encoder "
     "alone reached an F1 of 0.83 (95% CI [0.81, 0.85]); adding a cross-encoder raised it to 0.87, "
     "a difference significant at p = 0.004 under a paired bootstrap with approx. 10,000 resamples."),
    ("block",
     "| Configuration    | Precision | Recall | F1   |\n"
     "|------------------|-----------|--------|------|\n"
     "| Bi-encoder       | 0.79      | 0.88   | 0.83 |\n"
     "| + cross-encoder  | 0.85      | 0.89   | 0.87 |\n"
     "| + numeric guard  | 0.91      | 0.86   | 0.88 |"),
    ("prose",
     "Three properties mattered more to us than the headline score, and we report each of them "
     "separately below rather than folding them into a single number:"),
    ("block",
     "- the false-positive rate on same-topic text that was written independently;\n"
     "- recall on paraphrases that share almost no vocabulary with their source;\n"
     "- calibration, i.e. whether a reported score means the same thing at every corpus size."),
    ("prose",
     "The framing follows J. R. Firth's distributional principle, and the evaluation harness we "
     "used is documented at example.org/prism/eval.html for anyone who wishes to reproduce these "
     "numbers on their own corpus."),
    # Paraphrased in SOURCE_BLOCKS — the anchor for the paraphrase assertion.
    ("prose",
     "A similarity score computed against a large corpus should not be read as evidence of copying "
     "on its own, because the maximum over many comparisons drifts upward as the corpus grows."),
    ("block", "## References"),
    ("block",
     "[1] Wang, L., Chen, H., and Okafor, A. Lexical and semantic overlap in scholarly text. "
     "Journal of Examples, 2021.\n"
     "[2] Firth, J. R. A synopsis of linguistic theory. Studies in Linguistic Analysis, 1957.\n"
     "[3] Okafor, A. and Nakamura, T. Calibration of similarity thresholds. Proc. Examples, 2023."),
]

SOURCE_BLOCKS: List[Block] = [
    ("block", "# Semantic Representations for Text Reuse"),
    ("prose",
     "Distributional representations have reshaped how retrieval systems compare documents, and "
     "the literature on text reuse has followed the same path over the past decade."),
    # Verbatim copy of the manuscript passage above.
    ("prose",
     "Sentence embeddings capture semantic similarity that survives paraphrasing, but they are "
     "insensitive to the word order and factual detail that distinguish a genuine restatement from "
     "an unrelated sentence on the same topic."),
    # A genuine paraphrase of the manuscript's closing passage.
    ("prose",
     "When a similarity value is taken as the maximum across a large collection of candidate "
     "documents, it climbs with the size of that collection, so a high score by itself is not "
     "proof that any text was copied."),
    ("prose",
     "Evaluation on standard benchmarks shows consistent gains over earlier lexical baselines, "
     "though the margin narrows once high-overlap negatives are included in the test set."),
]


def _render(blocks: List[Block], *, wrap: bool) -> str:
    out: List[str] = []
    for kind, text in blocks:
        if kind == "prose" and wrap:
            out.append(textwrap.fill(text, width=WRAP_COLUMNS))
        else:
            out.append(text)
    return "\n\n".join(out) + "\n"


def flowed(blocks: List[Block] = None) -> str:
    """The manuscript with each paragraph on one long line."""
    return _render(MANUSCRIPT_BLOCKS if blocks is None else blocks, wrap=False)


def wrapped(blocks: List[Block] = None) -> str:
    """The same manuscript, hard-wrapped at 72 columns as an author's editor would leave it."""
    return _render(MANUSCRIPT_BLOCKS if blocks is None else blocks, wrap=True)


def source_text() -> str:
    """The companion source: one verbatim passage from the manuscript, one paraphrase of another."""
    return _render(SOURCE_BLOCKS, wrap=False)


# Passages a test can assert on by identity rather than by re-typing them.
VERBATIM_PASSAGE = MANUSCRIPT_BLOCKS[3][1]
PARAPHRASED_PASSAGE = MANUSCRIPT_BLOCKS[10][1]
STATS_SENTENCE_TAIL = "a difference significant at p = 0.004 under a paired bootstrap with approx. 10,000 resamples."
