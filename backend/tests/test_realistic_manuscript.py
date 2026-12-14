"""
Regression tests against a manuscript that looks like something a person would upload (ADR-0033).

ADR-0026 and ADR-0028 were both silent, both sat between the user's text and the encoder, and
both passed a green suite — because every fixture in it was clean, unwrapped prose. These tests
exist so that bug class fails loudly. Each one names the failure it is standing guard over.

Split deliberately:
  * parser/splitter assertions need no model and run everywhere;
  * matching assertions are `@requires_model`, because silence is the failure mode ADR-0028
    produced and only a real match can prove it is gone.
"""
from __future__ import annotations

import pymupdf
import pytest
from conftest import requires_model
from fixtures import (
    PARAPHRASED_PASSAGE,
    STATS_SENTENCE_TAIL,
    VERBATIM_PASSAGE,
    flowed,
    source_text,
    wrapped,
)

from services.document_parser import parse_document
from services.plagiarism_matcher import PlagiarismMatcher, SourceDoc, split_sentences


def _parse(text: str):
    return parse_document("manuscript.md", text.encode("utf-8"))


def _sentences(text: str):
    return [text[a:b].strip() for a, b in split_sentences(text)]


# ── The fixture is actually adversarial (guards the guard) ───────────────────

def test_fixture_really_is_hard_wrapped_and_flowed_is_not():
    """If the fixture stopped being wrapped, every test below would pass vacuously."""
    w, f = wrapped(), flowed()
    assert w != f
    prose_lines = [ln for ln in w.splitlines() if ln and not ln.startswith(("#", "|", "-", "["))]
    assert len(prose_lines) > 20, "the wrapped fixture should be many short lines"
    assert max(len(ln) for ln in prose_lines) <= 72
    # The flowed form keeps each paragraph on one long line.
    assert any(len(ln) > 150 for ln in f.splitlines())


def test_fixture_contains_the_traps_it_claims_to():
    f = flowed()
    for trap in ("p = 0.004", "41.3%", "et al.", "approx.", "Fig.", "i.e.", "J. R. Firth",
                 "example.org/prism/eval.html", "| Bi-encoder", "95% CI [0.81, 0.85]"):
        assert trap in f, f"fixture lost its {trap!r} trap"


# ── ADR-0028: hard-wrapped text must parse to the same prose as flowed text ──

def _collapse(text: str) -> str:
    """Whitespace-insensitive view of the prose.

    Byte equality is the wrong bar: wrapping may legitimately leave a newline *between* two
    sentences of a paragraph, and that is harmless because the splitter ends a sentence on
    `\\n` exactly as it does on `.`. What must hold is that the words, and where the sentences
    begin and end, are the same.
    """
    return " ".join(text.split())


def test_wrapped_and_flowed_produce_identical_prose():
    """THE ADR-0028 INVARIANT. Same prose, two layouts, one result.

    Before the fix a wrapped paragraph reached the encoder as five fragments instead of two
    sentences, and fragments under `min_sentence_words` were dropped entirely.
    """
    assert _collapse(_parse(wrapped()).text) == _collapse(_parse(flowed()).text)


def test_wrapped_and_flowed_yield_the_same_sentences():
    assert _sentences(_parse(wrapped()).text) == _sentences(_parse(flowed()).text)


def test_wrapped_prose_is_not_split_into_line_fragments():
    paragraphs = [p["text"] for p in _parse(wrapped()).paragraphs]
    assert any(VERBATIM_PASSAGE in p for p in paragraphs), \
        "a wrapped paragraph must be reassembled into one block, not kept as separate lines"


# ── ADR-0026: sentences with decimals/abbreviations must survive whole ───────

def test_a_sentence_full_of_statistics_is_not_truncated():
    """THE ADR-0026 INVARIANT. The splitter used to cut at `0.004` and drop the rest."""
    sentences = _sentences(_parse(flowed()).text)
    stats = [s for s in sentences if "2,480 sentence pairs" in s or "F1 of 0.83" in s]
    assert stats, "the statistics paragraph vanished"
    joined = " ".join(stats)
    assert STATS_SENTENCE_TAIL in joined, "the tail after the decimals was dropped"
    for figure in ("0.83", "0.81", "0.85", "0.87", "0.004", "10,000"):
        assert figure in joined, f"{figure} was lost to the splitter"


@pytest.mark.parametrize("fragment,why", [
    ("Wang et al. (2021) report", "'et al.' must not end a sentence"),
    ("(see Fig. 2)", "'Fig.' must not end a sentence"),
    ("approx. 10,000 resamples", "'approx.' must not end a sentence"),
    ("J. R. Firth's distributional principle", "author initials must not end a sentence"),
    ("example.org/prism/eval.html for anyone", "a URL must not end a sentence"),
    ("calibration, i.e. whether a reported score", "'i.e.' must not end a sentence"),
])
def test_abbreviations_initials_and_urls_stay_inside_their_sentence(fragment, why):
    assert any(fragment in s for s in _sentences(_parse(flowed()).text)), why


# ── Structure the parser must preserve or remove deliberately ────────────────

def test_table_rows_keep_their_line_structure():
    text = _parse(wrapped()).text
    assert "| Bi-encoder       | 0.79      | 0.88   | 0.83 |" in text, "a table was reflowed into prose"
    assert "| + numeric guard  | 0.91      | 0.86   | 0.88 |" in text


def test_bulleted_list_items_stay_on_their_own_lines():
    text = _parse(wrapped()).text
    bullets = [ln for ln in text.splitlines() if ln.startswith("- ")]
    assert len(bullets) == 3, f"expected 3 list items, got {bullets}"


@pytest.mark.parametrize("heading", [
    "References", "## References", "# Bibliography", "**References**",
    "3. References", "REFERENCES", "Works Cited", "## Literature Cited",
])
def test_bibliography_headings_are_recognised_however_they_are_marked_up(heading):
    """ADR-0033 bug 2: `## References` was not matched, so a markdown manuscript's
    bibliography was compared against — bibliographies repeat across papers by design."""
    from services.document_parser import _BIB_HEADING_RE
    assert _BIB_HEADING_RE.match(heading), f"{heading!r} should read as a bibliography heading"


@pytest.mark.parametrize("not_a_heading", [
    "Reference implementation details", "See the references section", "## Results",
])
def test_prose_is_not_mistaken_for_a_bibliography_heading(not_a_heading):
    from services.document_parser import _BIB_HEADING_RE
    assert not _BIB_HEADING_RE.match(not_a_heading)


def test_a_line_wrapping_after_a_semicolon_is_rejoined():
    """ADR-0033 bug 1: `;` and `:` sat in the 'already ended a sentence' lookbehind, so a
    line that wrapped after one kept its newline and the splitter cut the sentence there."""
    text = ("The bi-encoder alone reached an F1 of 0.83;\n"
            "adding a cross-encoder raised it to 0.87 overall.")
    parsed = parse_document("m.md", text.encode("utf-8"))
    assert len(_sentences(parsed.text)) == 1, "a semicolon mid-sentence must not end it"
    assert "0.87" in parsed.text


def test_a_line_wrapping_after_a_colon_is_rejoined():
    text = "We measured three things:\nprecision, recall and calibration across corpus sizes."
    parsed = parse_document("m.md", text.encode("utf-8"))
    assert len(_sentences(parsed.text)) == 1


def test_structure_is_still_protected():
    """Relaxing the join rule must not let a heading or list item be absorbed into prose."""
    text = "We measured three things:\n- precision\n- recall\n\n## Results\ntext follows here."
    parsed = parse_document("m.md", text.encode("utf-8"))
    assert "\n- precision" in parsed.text and "\n- recall" in parsed.text
    assert "## Results" in parsed.text
    assert "Results text follows" not in parsed.text, "a heading was absorbed into the prose below it"


@pytest.mark.parametrize("prev,line,joined,why", [
    ("the method described by", "Smith and colleagues in 2019.", True, "a capitalised continuation"),
    ("a difference significant at p", "= 0.004 under a bootstrap.", True, "an operator continuation"),
    ("as the authors put it,", '"the score is not a verdict".', True, "a quoted continuation"),
    ("shown in earlier work", "[12] and replicated since.", True, "a bracketed citation"),
    ("That ended the sentence.", "A new one begins here.", False, "a real sentence boundary"),
    ("Intro line", "- a list item", False, "a list item is structural"),
    ("Intro line", "## A heading", False, "a heading is structural"),
    ("## A heading", "prose beneath it", False, "prose is not absorbed into a heading"),
    ("| a | b |", "| c | d |", False, "table rows stay separate"),
])
def test_join_rule_cases(prev, line, joined, why):
    from services.document_parser import _continues_previous_line
    assert _continues_previous_line(prev, line) is joined, why


def test_reference_list_is_excluded_and_reported():
    parsed = _parse(flowed())
    assert "Journal of Examples, 2021" not in parsed.text, "the bibliography must not be matched against"
    assert parsed.excluded_reference_paragraphs >= 1
    assert any("reference list" in w.lower() for w in parsed.warnings)


# ── The same manuscript as a PDF ─────────────────────────────────────────────

def _as_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    lines = text.splitlines()
    per_page = 18
    for page_no, i in enumerate(range(0, len(lines), per_page), start=1):
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(60, 28, 545, 44),
                            "Detecting Reused Text — Journal of Examples 2026", fontsize=8)
        page.insert_textbox(pymupdf.Rect(60, 56, 545, 760), "\n".join(lines[i:i + per_page]), fontsize=9)
        page.insert_textbox(pymupdf.Rect(60, 775, 545, 792), str(page_no), fontsize=8)
    return doc.tobytes()


def test_the_same_manuscript_as_a_pdf_keeps_its_statistics():
    # Built from the wrapped form so it spans several pages: a running header can only be
    # detected as *repeated*, and on a one-page document it is indistinguishable from a title.
    parsed = parse_document("manuscript.pdf", _as_pdf(wrapped()))
    assert parsed.method == "pdf" and parsed.page_count >= 3
    for figure in ("0.004", "41.3", "2,480"):
        assert figure in parsed.text, f"{figure} was lost on the PDF path"
    assert not any("Journal of Examples 2026" in p["text"] for p in parsed.paragraphs), \
        "the running header should have been dropped"
    assert not any(p["text"].strip().isdigit() for p in parsed.paragraphs), \
        "page numbers should have been dropped"


# ── Matching: the failure ADR-0028 produced was silence ──────────────────────

@requires_model
@pytest.mark.parametrize("layout", ["flowed", "wrapped"])
def test_matches_are_found_in_both_layouts(layout):
    """0 matches -> 2 was the ADR-0028 symptom. Both layouts must find both passages."""
    doc = _parse(flowed() if layout == "flowed" else wrapped()).text
    src = [SourceDoc("s0", "source.md", _parse(source_text()).text)]
    result = PlagiarismMatcher().check(doc, src)

    kinds = {m["match_type"] for m in result["matches"]}
    assert "verbatim" in kinds, f"the copied passage was not found in the {layout} layout"
    assert result["matches"], f"no matches at all in the {layout} layout"

    verbatim = [m for m in result["matches"] if m["match_type"] == "verbatim"]
    assert any(m["words"] >= 20 for m in verbatim), "the verbatim run was fragmented"


@requires_model
def test_layout_does_not_change_what_is_reported():
    """The number that reaches the user must not depend on how the author wrapped their file."""
    src = [SourceDoc("s0", "source.md", _parse(source_text()).text)]
    m = PlagiarismMatcher()
    a = m.check(_parse(flowed()).text, src)["overall"]
    b = m.check(_parse(wrapped()).text, src)["overall"]
    assert a["match_count"] == b["match_count"]
    assert a["similarity_pct"] == pytest.approx(b["similarity_pct"], abs=0.01)


@requires_model
def test_the_paraphrased_passage_is_surfaced():
    doc = _parse(flowed()).text
    src = [SourceDoc("s0", "source.md", _parse(source_text()).text)]
    result = PlagiarismMatcher().check(doc, src)
    semantic = [m for m in result["matches"] if m["match_type"] in ("paraphrase", "translated")]
    assert semantic, "the paraphrase of the closing passage was not surfaced at all"
    assert any(m["doc_excerpt"].strip()[:40] in PARAPHRASED_PASSAGE for m in semantic), \
        "a semantic match was found, but not on the passage that was actually paraphrased"
