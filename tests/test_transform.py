import pytest

from veilindex.schema import Span
from veilindex.transform import STRATEGIES, letters, propagate, transform

T = "Priya Sharma met Omkar Rao. Priya Sharma paid. Dr. Priya Sharma left. PRIYA SHARMA signed."


def spans(text, *values):
    out = []
    for v, l in values:
        at = 0
        while (i := text.find(v, at)) >= 0:
            out.append(Span(i, i + len(v), l))
            at = i + len(v)
    return sorted(out)


def test_alias_is_consistent_and_typed():
    s = spans(T, ("Priya Sharma", "PERSON"), ("Omkar Rao", "PERSON"), ("PRIYA SHARMA", "PERSON"))
    out = transform(T, s, "alias")
    assert out == "[Person A] met [Person B]. [Person A] paid. Dr. [Person A] left. [Person A] signed."


def test_partial_name_joins_only_when_unambiguous():
    t = "Priya Sharma and Priya Rao. Priya left."
    out = transform(t, [Span(0, 12, "PERSON"), Span(17, 26, "PERSON"), Span(28, 33, "PERSON")], "alias")
    assert out == "[Person A] and [Person B]. [Person C] left."
    t = "Priya Sharma came. Priya left."
    assert transform(t, [Span(0, 12, "PERSON"), Span(19, 24, "PERSON")], "alias") == "[Person A] came. [Person A] left."


def test_alias_scope_is_one_document_but_keyed_links_across_documents():
    a, b = "Omkar Rao, then Priya Sharma", "Priya Sharma only"
    sa = spans(a, ("Omkar Rao", "PERSON"), ("Priya Sharma", "PERSON"))
    sb = spans(b, ("Priya Sharma", "PERSON"))
    assert transform(a, sa, "alias").endswith("[Person B]") and transform(b, sb, "alias").startswith("[Person A]")
    k = b"k" * 32
    tok = transform(b, sb, "keyed", k).split("]")[0]
    assert tok in transform(a, sa, "keyed", k)
    assert tok not in transform(a, sa, "keyed", b"z" * 32)


@pytest.mark.parametrize("strategy", list(STRATEGIES))
def test_no_strategy_keeps_a_value(strategy):
    t = "Card 4000 0012 3456 7899, DOB 12/03/1980, 14, Kasba Peth, Pune 411011 \u0939\u093f Zoë"
    vals = [("4000 0012 3456 7899", "FINANCIAL"), ("12/03/1980", "DOB"), ("14, Kasba Peth, Pune 411011", "ADDRESS"), ("Zoë", "PERSON")]
    out = transform(t, spans(t, *vals), strategy, b"k" * 32)
    assert not any(v in out for v, _ in vals) and "Kasba" not in out and "\u0939\u093f" in out


def test_context_keeps_only_coarse_facts():
    t = "born 12/03/1980 at 14, Kasba Peth, Pune 411011"
    out = transform(t, spans(t, ("12/03/1980", "DOB"), ("14, Kasba Peth, Pune 411011", "ADDRESS")), "context")
    assert out == "born a date in the 1980s at an address in Pune"


def test_propagate_covers_repeats_the_detector_missed():
    t = "Omkar Hegde signed. Later Hegde and Omkar Hegde returned. Hegdewar stayed."
    out = transform(t, propagate(t, [Span(0, 11, "PERSON")]), "typed")
    assert out == "[PERSON] signed. Later [PERSON] and [PERSON] returned. Hegdewar stayed."


def test_bad_spans_are_refused():
    for bad in ([Span(0, 5, "PERSON"), Span(3, 8, "PERSON")], [Span(0, 999, "PERSON")]):
        with pytest.raises(ValueError):
            transform("some text here", bad, "alias")
    with pytest.raises(ValueError):
        transform("x", [], "keyed")


def test_letters():
    assert [letters(i) for i in (0, 25, 26, 701, 702)] == ["A", "Z", "AA", "ZZ", "AAA"]
