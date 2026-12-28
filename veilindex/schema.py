"""Label taxonomy and span algebra shared by every detector, dataset and metric."""
from __future__ import annotations

from dataclasses import dataclass, replace

LABELS = ("PERSON", "ADDRESS", "EMAIL", "PHONE", "DOB", "FINANCIAL", "GOV_ID",
          "RECORD_ID", "NETWORK", "CREDENTIAL")


@dataclass(frozen=True, order=True)
class Span:
    start: int
    end: int
    label: str
    score: float = 1.0
    source: str = ""
    subtype: str = ""

    def overlaps(self, other: "Span") -> bool:
        return self.start < other.end and other.start < self.end


def trim(text: str, s: Span) -> Span | None:
    """Drop whitespace and dangling punctuation at the edges of a span."""
    a, b = s.start, s.end
    while a < b and (text[a].isspace() or text[a] in ",;:|*\"'"):
        a += 1
    while b > a and (text[b - 1].isspace() or text[b - 1] in ",;:|*\"'"):
        b -= 1
    return replace(s, start=a, end=b) if b > a else None


def merge_adjacent_persons(text: str, spans: list[Span]) -> list[Span]:
    """Join 'First' + 'Last' into one PERSON span so split and joined annotation styles compare equal."""
    out: list[Span] = []
    for s in sorted(spans):
        p = out[-1] if out else None
        if p and p.label == s.label == "PERSON" and p.end <= s.start and text[p.end:s.start] in ("", " "):
            out[-1] = replace(p, end=s.end, score=max(p.score, s.score))
        else:
            out.append(s)
    return out


def resolve(text: str, spans: list[Span], priority: dict[str, int] | None = None) -> list[Span]:
    """Turn overlapping proposals into disjoint spans WITHOUT ever uncovering a proposed character.

    Overlapping spans form a cluster. The cluster is covered by its union, and takes the label of its
    best member (source priority, then length, then score). Coverage-first is deliberate: for a privacy
    gate, losing three characters of an identifier is worse than masking three too many.
    """
    priority = priority or {}
    clean = sorted(t for s in spans if (t := trim(text, s)))
    clusters: list[list[Span]] = []
    end = -1
    for s in clean:
        if clusters and s.start < end:
            clusters[-1].append(s)
        else:
            clusters.append([s])
            end = s.end
        end = max(end, s.end)
    out = []
    for c in clusters:
        best = max(c, key=lambda s: (priority.get(s.source, 0), s.end - s.start, s.score))
        subtype = best.subtype or next((s.subtype for s in c if s.subtype and s.label == best.label), "")
        out.append(replace(best, start=min(s.start for s in c), end=max(s.end for s in c),
                           subtype=subtype, source="+".join(sorted({s.source for s in c if s.source}))))
    return merge_adjacent_persons(text, out)
