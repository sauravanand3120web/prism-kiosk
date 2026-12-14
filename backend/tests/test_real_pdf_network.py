"""
The parser, against a PDF nobody wrote for it (ADR-0033).

Every other parser test builds its own PDF with PyMuPDF, which means the fixture shares the
library — and therefore the assumptions — of the code under test. ADR-0028 was found only when
someone pointed the parser at a real academic PDF, so that check belongs in the suite rather
than in someone's memory of a good idea.

Network-gated: set ``PRISM_NETWORK_TESTS=1``. The default suite stays offline, which is a
property this project keeps deliberately.

A fetch failure **skips** rather than fails. The subject here is our parser, not arXiv's
uptime — a red build caused by someone else's rate limiter teaches nothing and trains people
to ignore the suite.
"""
from __future__ import annotations

import os
import re

import pytest

from services.document_parser import parse_document
from services.fulltext import FullTextFetcher
from services.plagiarism_matcher import split_sentences

pytestmark = pytest.mark.skipif(
    os.getenv("PRISM_NETWORK_TESTS") != "1",
    reason="network test; set PRISM_NETWORK_TESTS=1 to run",
)

# "Attention Is All You Need" — a stable, permanently archived arXiv v-pinned PDF.
PDF_URL = "https://arxiv.org/pdf/1706.03762v7"


@pytest.fixture(scope="module")
def real_pdf() -> bytes:
    import requests
    try:
        resp = requests.get(PDF_URL, timeout=30,
                            headers={"User-Agent": "PRISM-tests (+https://github.com/HarshalAndhale9657/P.R.I.S.M)"})
        if resp.status_code != 200 or not resp.content.startswith(b"%PDF"):
            pytest.skip(f"could not fetch the test PDF (HTTP {resp.status_code})")
        return resp.content
    except Exception as exc:                       # network down, DNS, proxy, rate limit
        pytest.skip(f"could not fetch the test PDF: {str(exc)[:100]}")


def test_a_real_paper_parses_into_usable_prose(real_pdf):
    parsed = parse_document("attention.pdf", real_pdf)
    assert parsed.method == "pdf"
    assert parsed.page_count and parsed.page_count > 5
    words = len(re.findall(r"\w+", parsed.text))
    assert words > 2000, f"only {words} words extracted from a full paper"

    # Offsets must address the text exactly — the highlighting in the UI depends on it.
    for p in parsed.paragraphs[:50]:
        assert parsed.text[p["start"]:p["end"]] == p["text"]


def test_a_real_paper_yields_whole_sentences_not_line_fragments(real_pdf):
    """The ADR-0026/0028 failure mode, on text we did not author: fragments, not sentences."""
    parsed = parse_document("attention.pdf", real_pdf)
    sentences = [parsed.text[a:b].strip() for a, b in split_sentences(parsed.text)]
    sentences = [s for s in sentences if len(re.findall(r"\w+", s)) >= 3]
    assert len(sentences) > 100

    lengths = sorted(len(re.findall(r"\w+", s)) for s in sentences)
    median = lengths[len(lengths) // 2]
    assert median >= 8, (
        f"median sentence is {median} words — that is line fragments, not prose"
    )


def test_a_real_papers_reference_list_is_excluded(real_pdf):
    parsed = parse_document("attention.pdf", real_pdf)
    assert parsed.excluded_reference_paragraphs > 0, "no bibliography was detected in a real paper"
    assert any("reference list" in w.lower() for w in parsed.warnings)


def test_running_headers_do_not_survive_as_paragraphs(real_pdf):
    parsed = parse_document("attention.pdf", real_pdf)
    texts = [p["text"].strip() for p in parsed.paragraphs]
    assert not any(t.isdigit() for t in texts), "bare page numbers leaked into the prose"


def test_the_fetcher_accepts_a_real_open_access_pdf():
    """The W4b path end to end: fetch policy, size cap, %PDF sniff, parse (ADR-0021)."""
    fetcher = FullTextFetcher(timeout=30.0)
    got = fetcher.fetch(PDF_URL)
    if got is None:
        pytest.skip("the OA fetch did not succeed in this environment")
    assert len(re.findall(r"\w+", got.text)) > 2000
    assert got.page_count and got.byte_size > 10_000
