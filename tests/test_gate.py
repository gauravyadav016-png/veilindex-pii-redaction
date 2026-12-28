"""Privacy boundary tests. A unique canary in each field must never cross into the index, files or logs."""
import logging
import socket
from pathlib import Path

import pytest

import veilindex.retrieve as R
from veilindex.audit import report, residual_findings
from veilindex.gate import Gate, GateError, ReviewedDocument
from veilindex.transform import STRATEGIES, transform

CANARIES = {"name": "Vaidehi Mahapatra", "pan": "QWEXT4821Z", "aadhaar": "0417 5526 9083", "mail": "vm.canary@example.com",
            "phone": "+91 57391 20846", "card": "4000 0048 1516 2341"}
DOC = ("Applicant: {name}\nPAN: {pan}\nAadhaar: {aadhaar}\nEmail: {mail}\nPhone: {phone}\nCard: {card}\n\n"
       "{name} asked for a refund after the washing machine overheated.").format(**CANARIES)


def leaks(text):
    flat = "".join(c for c in text.lower() if c.isalnum())
    return [k for k, v in CANARIES.items() if "".join(c for c in v.lower() if c.isalnum()) in flat]


def approve(gate, text=DOC):
    d = gate.ingest_text(text)
    d.reviewed = True
    return d, gate.approve(d)


@pytest.mark.parametrize("strategy", list(STRATEGIES))
def test_canaries_never_reach_encoder_or_index(detector, monkeypatch, strategy):
    seen = []
    real = R.embed
    monkeypatch.setattr(R, "embed", lambda texts, *a, **k: (seen.extend(texts), real(texts, *a, **k))[1])
    g = Gate(detector, strategy)
    approve(g)
    safe, hits = g.search(f"refund for {CANARIES['name']} PAN {CANARIES['pan']}")
    assert hits and seen
    assert leaks(" ".join(seen)) == [] and leaks(safe) == [] and leaks(" ".join(g.index.chunks)) == []


def test_unreviewed_document_is_blocked(gate):
    d = gate.ingest_text(DOC)
    with pytest.raises(GateError, match="review"):
        gate.approve(d)
    assert gate.index.chunks == []


def test_edit_after_review_requires_a_new_review(gate):
    d = gate.ingest_text(DOC)
    d.reviewed = True
    d.add_value("washing machine", "RECORD_ID")
    with pytest.raises(GateError):
        gate.approve(d)


def test_only_the_gate_can_create_reviewed_documents():
    with pytest.raises(GateError):
        ReviewedDocument(object(), "x", "raw text", "alias", {})


def test_missed_span_is_reported_and_reviewer_can_fix_it(regex):
    g = Gate(regex)  # regex alone misses names on purpose
    d = g.ingest_text(DOC)
    assert "Vaidehi" in g.preview(d)
    assert d.add_value("vaidehi mahapatra", "PERSON") == 2
    assert leaks(g.preview(d)) == []


def test_query_hides_values_known_from_reviewed_documents(regex):
    g = Gate(regex)  # regex alone cannot recognise a name in a question
    d = g.ingest_text(DOC)
    d.add_value(CANARIES["name"], "PERSON")
    d.reviewed = True
    g.approve(d)
    assert g.sanitise_query("did Mahapatra get a refund?") == "did [REDACTED] get a refund?"
    assert leaks(g.sanitise_query("vaidehi mahapatra's refund")) == [] and "ahapatra" not in g.sanitise_query("Mahapatra's refund")
    assert not any(c.encode() in b"".join(g._fingerprints) for c in CANARIES.values())
    g.reset()
    assert g._fingerprints == {}


def test_audit_flags_a_value_the_first_pass_missed(regex):
    out = residual_findings("Ref [Person A] code QWEXT4821Z and ZX99812345", [regex])
    assert len(out) == 2
    assert residual_findings("[Person A] has [PAN B], an address in Pune", [regex]) == []


def test_report_counts(regex):
    from veilindex.transform import transform
    sp = regex(DOC)
    r = report(DOC, sp, transform(DOC, sp, "alias"))
    assert r["verbatim_survivors"] == 0 and r["detected"] == len(sp) and r["residual"] == []


def test_raw_text_is_dropped_on_approval_and_reset(gate):
    d, _ = approve(gate)
    assert d.raw == "" and d.spans == [] and gate.drafts == {}
    d2 = gate.ingest_text(DOC)
    gate.reset()
    assert d2.raw == "" and gate.documents == {} and gate.index.chunks == [] and gate.search("refund")[1] == []


def test_strategy_locked_after_indexing(gate):
    approve(gate)
    with pytest.raises(GateError):
        gate.set_strategy("mask")


def test_repr_hides_content(gate):
    assert leaks(repr(gate.ingest_text(DOC))) == []


def test_nothing_is_written_logged_or_sent(gate, monkeypatch, caplog, capsys):
    opened, real_open = [], open

    def spy(f, mode="r", *a, **k):
        if any(c in str(mode) for c in "wax+"):
            opened.append(str(f))
        return real_open(f, mode, *a, **k)

    def no_net(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr("builtins.open", spy)
    monkeypatch.setattr(Path, "open", lambda self, mode="r", *a, **k: spy(self, mode, *a, **k))
    monkeypatch.setattr(socket.socket, "connect", no_net)
    monkeypatch.setattr(socket, "getaddrinfo", no_net)
    with caplog.at_level(logging.DEBUG):
        approve(gate)
        gate.search(f"what about {CANARIES['name']}")
    out = capsys.readouterr()
    assert [f for f in opened if f not in ("nul", "/dev/null")] == []
    assert leaks(caplog.text + out.out + out.err) == []


def test_audit_flags_a_hidden_value_in_another_case(regex):
    from veilindex.schema import Span
    raw = "Vaidehi Mahapatra called. Filed by VAIDEHI MAHAPATRA."
    spans = [Span(0, 17, "PERSON")]
    r = report(raw, spans, transform(raw, spans, "mask"), [regex])
    assert r["verbatim_survivors"] == 1 and [s.label for s in r["residual"]] == ["PERSON"]
