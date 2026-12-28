"""Transformations. Every strategy receives the SAME spans, so comparisons isolate the replacement."""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata

from .schema import Span

STRATEGIES = {
    "mask": "Blanket mask: every value becomes [REDACTED].",
    "typed": "Typed mask: every value becomes its category, such as [PERSON].",
    "alias": "Document-scoped alias: Person A, Person B. The same value keeps its alias inside one document only.",
    "context": "Contextual redaction: aliases, but low-risk context stays (city and state, birth decade, bank vs card).",
    "keyed": "Session-keyed alias: the same value maps to the same token in every document. Searchable, but linkable.",
}
WORD = {"PERSON": "Person", "ADDRESS": "Address", "EMAIL": "Email", "PHONE": "Phone", "DOB": "Birth date",
        "FINANCIAL": "Account", "GOV_ID": "Identity number", "RECORD_ID": "Record", "NETWORK": "Network address",
        "CREDENTIAL": "Credential"}
_TITLES = re.compile(r"^(?:mr|mrs|ms|dr|shri|smt|kum|prof)\.?\s+", re.I)
# Cities large enough that naming one reveals little on its own (all above about 1 million people).
BIG_CITIES = ("Mumbai", "Delhi", "Bengaluru", "Bangalore", "Hyderabad", "Ahmedabad", "Chennai", "Kolkata", "Pune",
              "Jaipur", "Lucknow", "Kanpur", "Nagpur", "Indore", "Bhopal", "Patna", "Vadodara", "Coimbatore",
              "Kochi", "Surat", "Visakhapatnam")
_CITY = re.compile(r"\b(" + "|".join(BIG_CITIES) + r")\b", re.I)


def canonical(value: str, label: str) -> str:
    """Normalise a value so trivially different spellings share an alias."""
    v = unicodedata.normalize("NFKC", value).casefold().strip()
    if label == "PERSON":
        return " ".join(re.sub(r"[^\w ]", " ", _TITLES.sub("", v)).split())
    if label == "PHONE":
        return re.sub(r"\D", "", v)[-10:]
    if label in ("GOV_ID", "FINANCIAL", "RECORD_ID"):
        return re.sub(r"[^a-z0-9@]", "", v)
    return " ".join(v.split())


def letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


class _Aliases:
    """Lives only for one transform() call. 'Priya' alone joins 'Priya Sharma' when unambiguous."""

    def __init__(self):
        self.maps: dict[str, dict[str, str]] = {}

    def get(self, value: str, label: str) -> str:
        m, key = self.maps.setdefault(label, {}), canonical(value, label)
        if key not in m and label == "PERSON":
            toks = set(key.split())
            hits = {a for k, a in m.items() if toks and (toks < set(k.split()) or set(k.split()) < toks)}
            if len(hits) == 1:
                m[key] = hits.pop()
        if key not in m:
            m[key] = letters(len(set(m.values())))
        return m[key]


def _context(value: str, label: str, subtype: str, alias: str) -> str:
    if label == "ADDRESS" and (c := _CITY.search(value)):
        return f"an address in {c.group(1).title()}"
    if label == "DOB" and (y := re.search(r"(?:19|20)\d\d", value)):
        return f"a date in the {y.group()[:3]}0s"
    if label in ("FINANCIAL", "GOV_ID") and subtype.isupper():
        kind = {"CARD": "payment card", "UPI": "UPI handle", "IFSC": "branch code", "ACCOUNT": "bank account",
                "AADHAAR": "Aadhaar number", "PAN": "PAN", "VOTER_ID": "voter ID", "PASSPORT": "passport number",
                "DRIVING_LICENCE": "driving licence", "GSTIN": "GSTIN", "US_SSN": "SSN"}.get(subtype)
        if kind:
            return f"[{kind} {alias}]"
    return f"[{WORD[label]} {alias}]"


def transform(text: str, spans: list[Span], strategy: str, key: bytes | None = None) -> str:
    """Replace disjoint spans. The alias map is local and is dropped on return."""
    if strategy == "raw":
        return text
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    if strategy == "keyed" and not key:
        raise ValueError("keyed aliases need a session key")
    aliases, out, pos = _Aliases(), [], 0
    for s in sorted(spans):
        if s.start < pos or s.end > len(text) or s.start >= s.end:
            raise ValueError("spans must be disjoint and inside the text")
        value = text[s.start:s.end]
        if strategy == "mask":
            rep = "[REDACTED]"
        elif strategy == "typed":
            rep = f"[{s.label}]"
        elif strategy == "keyed":
            tag = hmac.new(key, f"{s.label}|{canonical(value, s.label)}".encode(), hashlib.sha256).hexdigest()[:8]
            rep = f"[{WORD[s.label]} {tag}]"
        elif strategy == "alias":
            rep = f"[{WORD[s.label]} {aliases.get(value, s.label)}]"
        else:
            rep = _context(value, s.label, s.subtype, aliases.get(value, s.label))
        out += [text[pos:s.start], rep]
        pos = s.end
    return "".join(out) + text[pos:]


def propagate(text: str, spans: list[Span]) -> list[Span]:
    """If a value was detected once, cover its other exact occurrences in the same document too."""
    from .schema import resolve
    extra = []
    for v, s in {text[s.start:s.end]: s for s in spans}.items():
        parts = [v] + ([p for p in v.split() if len(p) > 3 and p.isalpha()] if s.label == "PERSON" else [])
        for p in parts:
            if len(p) < 4:
                continue
            for m in re.finditer(rf"(?<!\w){re.escape(p)}(?!\w)", text):
                if not any(m.start() < t.end and t.start < m.end() for t in spans):
                    extra.append(Span(m.start(), m.end(), s.label, s.score, "propagated", s.subtype))
    return resolve(text, spans + extra)
