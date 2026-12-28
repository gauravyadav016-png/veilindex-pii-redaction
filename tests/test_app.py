"""Drive the real dashboard pages headlessly."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent


def page(name):
    at = AppTest.from_file(str(ROOT / "app_pages" / f"{name}.py"), default_timeout=120)
    return at.run()


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    return at.run()


def test_review_to_index_flow():
    at = page("review")
    assert not at.exception
    at = click(at, "Open a sample letter")
    assert not at.exception and at.session_state.draft.raw
    index = next(b for b in at.button if b.label == "Index the clean copy")
    assert index.disabled
    next(c for c in at.checkbox).check()
    at = at.run()
    at = click(at, "Index the clean copy")
    assert not at.exception
    gate = at.session_state.gate
    assert len(gate.documents) == 1 and gate.drafts == {} and at.session_state.draft is None
    at = click(at, "Clear session")
    assert at.session_state.gate.documents == {} and at.session_state.gate.index.chunks == []


def test_reviewer_can_hide_missed_text():
    at = click(page("review"), "Open a sample letter")
    word = next(w for w in at.session_state.draft.raw.split() if w.isalpha() and len(w) > 5)
    at.text_input[0].set_value(word)
    at = click(at, "Hide it everywhere")
    assert not at.exception
    assert word not in at.session_state.gate.preview(at.session_state.draft).split()


def test_second_opinion_flags_more():
    at = click(page("review"), "Open a sample letter")
    at.session_state.draft.spans = []  # pretend the main detector found nothing
    base = int(next(m for m in at.run().metric if m.label == "Possible misses").value)
    at.toggle[0].set_value(True)
    at = at.run()
    assert not at.exception and int(next(m for m in at.metric if m.label == "Possible misses").value) >= base > 0


def test_search_page_explains_empty_state():
    at = page("search")
    assert not at.exception and any("Nothing is indexed" in m.value for m in at.markdown)
