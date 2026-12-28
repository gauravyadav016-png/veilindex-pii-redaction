"""Residual-exposure audit for live documents, where no gold labels exist."""
from __future__ import annotations

import re

from .detect import RegexDetector
from .schema import Span

_REPLACED = re.compile(r"\[[^\[\]\n]{1,40}\]|\ban address in [A-Z]\w+|\ba date in the \d{4}s")
_DIGIT_RUN = re.compile(r"(?<!\w)(?=(?:\S*\d){6})[\w/@.+-]{6,}")


def residual_findings(sanitised: str, detectors) -> list[Span]:
    """Re-scan sanitised text. Hits outside replacement tokens are values the first pass may have missed.

    This is an estimate, not a leak measurement: it cannot see what every detector misses.
    """
    blocked = [m.span() for m in _REPLACED.finditer(sanitised)]
    out: list[Span] = []
    for det in detectors:
        for s in det(sanitised):
            if not any(s.start < b and a < s.end for a, b in blocked) and not any(s.overlaps(o) for o in out):
                out.append(s)
    for m in _DIGIT_RUN.finditer(sanitised):  # any long digit-bearing token deserves a look
        s = Span(m.start(), m.end(), "RECORD_ID", 0.3, "digit-run")
        if not any(s.start < b and a < s.end for a, b in blocked) and not any(s.overlaps(o) for o in out):
            out.append(s)
    return sorted(out)


def report(raw: str, spans: list[Span], sanitised: str, detectors=None) -> dict:
    residual = residual_findings(sanitised, detectors or [RegexDetector()])
    # A hidden value may survive in another letter case, which exact-match propagation does not cover.
    survivors = [Span(m.start(), m.end(), s.label, 0.9, "survivor") for v, s in {raw[s.start:s.end]: s for s in spans if s.end - s.start > 3}.items()
                 for m in re.finditer(rf"(?<!\w){re.escape(v)}(?!\w)", sanitised, re.I)]
    verbatim = len(survivors)
    residual = sorted(residual + [v for v in survivors if not any(v.overlaps(o) for o in residual)])
    masked = sum(s.end - s.start for s in spans)
    by_label: dict[str, int] = {}
    for s in spans:
        by_label[s.label] = by_label.get(s.label, 0) + 1
    return {"detected": len(spans), "by_label": by_label, "masked_char_share": masked / max(1, len(raw)),
            "verbatim_survivors": verbatim, "residual": residual,
            "low_confidence": sum(1 for s in spans if s.score < 0.7)}
