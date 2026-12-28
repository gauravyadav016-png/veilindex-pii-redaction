"""The privacy boundary. Raw text lives in a Draft; only a ReviewedDocument can reach the index.

Nothing here writes to disk or logs content. Drafts hold no filename, only a random id.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field

from .detect import default_detector
from .ingest import Extracted, extract
from .retrieve import Index
from .schema import LABELS, Span, resolve, trim
from .transform import canonical, propagate, transform

_SEAL = object()


class GateError(RuntimeError):
    pass


class ReviewedDocument:
    """Sanitised text plus counts. Only Gate.approve can build one."""
    __slots__ = ("doc_id", "text", "strategy", "counts")

    def __init__(self, seal, doc_id: str, text: str, strategy: str, counts: dict[str, int]):
        if seal is not _SEAL:
            raise GateError("ReviewedDocument can only be created by Gate.approve")
        self.doc_id, self.text, self.strategy, self.counts = doc_id, text, strategy, counts


@dataclass
class Draft:
    doc_id: str
    raw: str = field(repr=False)
    spans: list[Span] = field(repr=False)
    info: dict = field(default_factory=dict)
    reviewed: bool = False

    def add(self, start: int, end: int, label: str) -> None:
        if label not in LABELS:
            raise GateError("Unknown category.")
        if not 0 <= start < end <= len(self.raw):
            raise GateError("The selection is outside the document.")
        s = trim(self.raw, Span(start, end, label, 1.0, "reviewer"))
        if s is None:
            raise GateError("The selection contains no text.")
        self.spans = propagate(self.raw, resolve(self.raw, self.spans + [s], {"reviewer": 9}))
        self.reviewed = False

    def add_value(self, value: str, label: str) -> int:
        """Mark every occurrence of a typed value. Returns how many were found."""
        value, n, at = value.strip(), 0, 0
        if len(value) < 2:
            raise GateError("Enter at least two characters.")
        low, needle = self.raw.casefold(), value.casefold()
        if len(low) != len(self.raw):  # rare Unicode where case folding changes length
            low, needle = self.raw, value
        while (i := low.find(needle, at)) >= 0:
            self.add(i, i + len(needle), label)
            n, at = n + 1, i + len(needle)
        return n

    def remove(self, index: int) -> None:
        self.spans = [s for i, s in enumerate(self.spans) if i != index]
        self.reviewed = False


class Gate:
    """One in-memory session: ingest -> detect -> review -> sanitise -> index -> search."""

    def __init__(self, detector=None, strategy: str = "mask", encoder: str = "bge"):
        # Defaults follow the benchmark in the README: masks with BGE and dense search scored best among the protected versions.
        self.detector = detector or default_detector()
        self.strategy = strategy
        self._key = secrets.token_bytes(32)  # only used by the 'keyed' strategy; dies with the session
        self._fingerprints: dict[bytes, str] = {}  # keyed hash of a hidden value -> category, never the value
        self.index = Index(encoder)
        self.drafts: dict[str, Draft] = {}
        self.documents: dict[str, ReviewedDocument] = {}

    def _fingerprint(self, piece: str) -> bytes:
        return hmac.new(self._key, piece.encode(), hashlib.sha256).digest()

    def _remember(self, raw: str, spans: list[Span]) -> None:
        for s in spans:
            whole = canonical(raw[s.start:s.end], s.label)
            for piece in [w for w in whole.split() if len(w) > 2] if s.label == "PERSON" else [whole]:
                self._fingerprints[self._fingerprint(piece)] = s.label

    def _known_values(self, query: str) -> list[Span]:
        """Words of the query that match something a reviewer already approved for hiding.

        A typed question has little context and no human review, so the detector alone can miss a name.
        """
        out = []
        for m in re.finditer(r"[^\s,;:?!()\"'\u2019]+", query):
            for label in LABELS:
                if self._fingerprints.get(self._fingerprint(canonical(m.group(), label).strip("."))) == label:
                    out.append(Span(m.start(), m.end(), label, 1.0, "known-value"))
                    break
        return out

    def ingest(self, data: bytes, filename: str) -> Draft:
        ex: Extracted = extract(data, filename)
        return self.ingest_text(ex.text, {"pages": ex.pages, "method": ex.method,
                                          "ocr_confidence": ex.ocr_confidence, "warnings": ex.warnings})

    def ingest_text(self, text: str, info: dict | None = None) -> Draft:
        d = Draft("doc-" + secrets.token_hex(3), text, propagate(text, self.detector(text)), info or {})
        self.drafts[d.doc_id] = d
        return d

    def preview(self, draft: Draft, strategy: str | None = None) -> str:
        return transform(draft.raw, draft.spans, strategy or self.strategy, self._key)

    def approve(self, draft: Draft) -> ReviewedDocument:
        """Requires an explicit human review. The raw text and spans are dropped here."""
        if draft.doc_id not in self.drafts:
            raise GateError("This document is not waiting for review.")
        if not draft.reviewed:
            raise GateError("Confirm the review before indexing.")
        text = self.preview(draft)
        counts: dict[str, int] = {}
        for s in draft.spans:
            counts[s.label] = counts.get(s.label, 0) + 1
        doc = ReviewedDocument(_SEAL, draft.doc_id, text, self.strategy, counts)
        self.index.add(doc.doc_id, doc.text)
        self.documents[doc.doc_id] = doc
        self._remember(draft.raw, draft.spans)
        del self.drafts[draft.doc_id]
        draft.raw, draft.spans = "", []
        return doc

    def sanitise_query(self, query: str) -> str:
        """Queries are data too: they pass the same detector and strategy, in their own alias scope."""
        if len(query) > 1000:
            raise GateError("The question is too long. Use at most 1,000 characters.")
        spans = resolve(query, self.detector(query) + self._known_values(query))
        return transform(query, propagate(query, spans), self.strategy, self._key)

    def search(self, query: str, k: int = 5, mode: str = "dense") -> tuple[str, list]:
        safe = self.sanitise_query(query)
        return safe, self.index.search(safe, k, mode)

    def set_strategy(self, strategy: str) -> None:
        if self.documents:
            raise GateError("Reset the session before changing the strategy: indexed text cannot be re-derived.")
        self.strategy = strategy

    def reset(self) -> None:
        self.index.clear()
        for d in self.drafts.values():
            d.raw, d.spans = "", []
        self.drafts.clear()
        self.documents.clear()
        self._fingerprints.clear()
        self._key = secrets.token_bytes(32)
