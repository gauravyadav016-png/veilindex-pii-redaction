"""Detection engines. All return disjoint, sorted Span lists over the original text."""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from .checksums import gstin_ok, luhn_ok, verhoeff_ok
from .schema import Span, resolve

ROOT = Path(__file__).resolve().parent.parent
HF_MODEL = ROOT / "models" / "ner_transformer"

# (label, subtype, base score, pattern, context that must appear nearby or None)
_RULES: list[tuple[str, str, float, str, str | None]] = [
    ("EMAIL", "EMAIL", 0.99, r"\b[\w.+%-]+ ?@ ?[\w-]+(?:\.[\w-]+)+\b", None),
    ("FINANCIAL", "UPI", 0.9, r"\b[\w.\-]{2,}@[A-Za-z]{2,}\b(?!\.\w)", None),
    ("GOV_ID", "GSTIN", 0.97, r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", None),
    ("GOV_ID", "PAN", 0.95, r"\b[A-Z]{5} ?\d{4} ?[A-Z]\b", None),
    ("GOV_ID", "AADHAAR", 0.8, r"(?<![\w-])\d{4}[ -]?\d{4}[ -]?\d{4}(?![\d-]| \d)", None),
    ("GOV_ID", "VOTER_ID", 0.85, r"\b[A-Z]{3}\d{7}\b", r"voter|epic|elector|election"),
    ("GOV_ID", "PASSPORT", 0.85, r"\b[A-Z] ?\d{7}\b", r"passport"),
    ("GOV_ID", "DRIVING_LICENCE", 0.9, r"\b[A-Z]{2}[- ]?\d{2}[- ]?(?:19|20)\d{2}[- ]?\d{7}\b", None),
    ("GOV_ID", "US_SSN", 0.9, r"\b\d{3}-\d{2}-\d{4}\b", None),
    ("FINANCIAL", "IFSC", 0.95, r"\b[A-Z]{4}0[A-Z0-9]{6}\b", None),
    ("FINANCIAL", "CARD", 0.9, r"(?<![\w-])(?:\d[ -]?){12,18}\d(?![\w-])", None),
    ("FINANCIAL", "ACCOUNT", 0.8, r"\b[A-Z]{0,2}\d{8,18}\b",
     r"a/?c\b|account|acct|iban|routing|beneficiary"),
    ("PHONE", "PHONE", 0.85, r"(?<![\w.+-])(?:\+?91[ -]?|0)?[5-9]\d{4}[ -]?\d{5}(?![\w-])",
     r"\+91|phone|mobile|tel|contact|call|whatsapp|\bmob\b|\bph\b|cell|reach"),
    ("PHONE", "PHONE", 0.8, r"(?<![\w.])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)|\d{2,4})[ .-]\d{3,4}[ .-]\d{3,5}(?:x\d+)?(?![\w-])",
     r"\+\d|phone|mobile|tel|contact|call|fax|cell|reach"),
    ("DOB", "DOB", 0.9, r"\b(?:\d{1,2}[/.\- ](?:\d{1,2}|[A-Za-z]{3,9})[/.\- ]\d{4}|\d{4}[-/.]\d{2}[-/.]\d{2}|[A-Z][a-z]+ \d{1,2}, \d{4})\b",
     r"birth|\bdob\b|\bborn\b|d\.o\.b"),
    ("NETWORK", "IPV4", 0.95, r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b", None),
    ("NETWORK", "IPV6", 0.95, r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){4,7}[0-9a-fA-F]{1,4}(?![\w:])", None),
]
RULES = [(l, st, sc, re.compile(p), re.compile(c, re.I) if c else None) for l, st, sc, p, c in _RULES]
CONTEXT_CHARS = 40
_CHECKS = {"AADHAAR": verhoeff_ok, "CARD": luhn_ok, "GSTIN": gstin_ok}


class RegexDetector:
    """Patterns + context words + check digits.

    strict_checksum=True rejects values whose check digit fails. That is the usual advice, and the
    ablation shows why it is wrong for a privacy gate: one OCR error un-redacts the identifier.
    """
    name = "regex"

    def __init__(self, strict_checksum: bool = False):
        self.strict = strict_checksum

    def __call__(self, text: str) -> list[Span]:
        found = []
        for label, sub, score, pat, ctx in RULES:
            for m in pat.finditer(text):
                # Context is looked up on the same line, before the value, or within the match itself.
                left = text[max(0, m.start() - CONTEXT_CHARS):m.end()]
                if ctx and not ctx.search(left):
                    continue
                if check := _CHECKS.get(sub):
                    ok = check(m.group())
                    if not ok and (self.strict or sub == "CARD"):
                        continue  # 13-19 digit runs are too common to flag as cards without Luhn
                    score_ = min(0.99, score + 0.1) if ok else score - 0.2
                else:
                    score_ = score
                found.append(Span(m.start(), m.end(), label, score_, self.name, sub))
        return resolve(text, found)


@lru_cache(maxsize=1)
def _presidio_engine():
    import tldextract
    # Presidio's email check otherwise downloads the public suffix list. Use the bundled snapshot.
    offline = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
    tldextract.extract = offline
    tldextract.tldextract.TLD_EXTRACTOR = offline

    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer import predefined_recognizers as pr
    from presidio_analyzer.nlp_engine import NlpEngineProvider

    nlp = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": "en_core_web_lg"}],
    }).create_engine()
    reg = RecognizerRegistry(supported_languages=["en"])
    reg.load_predefined_recognizers(languages=["en"], nlp_engine=nlp)

    # Test IDs in this project are non-issuable by design (Aadhaar starting 0/1, unallocated mobile
    # series). Stock validators would reject them and unfairly sink the baseline, so relax just that.
    class FixtureAadhaar(pr.InAadhaarRecognizer):
        def validate_result(self, pattern_text):
            return verhoeff_ok(pattern_text)

    have = {type(r).__name__ for r in reg.recognizers}
    for cls in ("InAadhaarRecognizer", "PhoneRecognizer"):
        if cls in have:
            reg.remove_recognizer(cls)
    reg.add_recognizer(FixtureAadhaar(supported_language="en"))
    reg.add_recognizer(pr.PhoneRecognizer(supported_language="en", leniency=0,
                                          supported_regions=("US", "GB", "IN")))
    for cls in ("InPanRecognizer", "InVoterRecognizer", "InPassportRecognizer", "InGstinRecognizer",
                "InVehicleRegistrationRecognizer"):
        if hasattr(pr, cls) and cls not in have:
            reg.add_recognizer(getattr(pr, cls)(supported_language="en"))
    return AnalyzerEngine(registry=reg, nlp_engine=nlp, supported_languages=["en"])


PRESIDIO_MAP = {
    "PERSON": "PERSON", "LOCATION": "ADDRESS", "EMAIL_ADDRESS": "EMAIL", "PHONE_NUMBER": "PHONE",
    "DATE_TIME": "DOB", "CREDIT_CARD": "FINANCIAL", "IBAN_CODE": "FINANCIAL", "US_BANK_NUMBER": "FINANCIAL",
    "CRYPTO": "FINANCIAL", "US_SSN": "GOV_ID", "US_ITIN": "GOV_ID", "US_PASSPORT": "GOV_ID",
    "US_DRIVER_LICENSE": "GOV_ID", "UK_NHS": "GOV_ID", "UK_NINO": "GOV_ID", "IN_AADHAAR": "GOV_ID",
    "IN_PAN": "GOV_ID", "IN_VOTER": "GOV_ID", "IN_PASSPORT": "GOV_ID", "IN_GSTIN": "GOV_ID",
    "IN_VEHICLE_REGISTRATION": "RECORD_ID", "MEDICAL_LICENSE": "RECORD_ID", "IP_ADDRESS": "NETWORK",
}
_PRESIDIO_SUB = {"IN_AADHAAR": "AADHAAR", "IN_PAN": "PAN", "IN_VOTER": "VOTER_ID",
                 "IN_PASSPORT": "PASSPORT", "IN_GSTIN": "GSTIN", "CREDIT_CARD": "CARD", "US_SSN": "US_SSN"}


class PresidioDetector:
    """Microsoft Presidio with en_core_web_lg and its Indian recognisers enabled."""
    name = "presidio"

    def __init__(self, threshold: float = 0.4, drop: tuple[str, ...] = ()):
        self.threshold, self.drop = threshold, set(drop)
        self.engine = _presidio_engine()

    def __call__(self, text: str) -> list[Span]:
        res = self.engine.analyze(text, language="en", score_threshold=self.threshold,
                                  entities=[e for e in PRESIDIO_MAP if e not in self.drop])
        return resolve(text, [Span(r.start, r.end, PRESIDIO_MAP[r.entity_type], float(r.score), self.name,
                                   _PRESIDIO_SUB.get(r.entity_type, "")) for r in res])


def decode_bio(offsets, labels, probs, min_score: float = 0.0) -> list[tuple[int, int, str, float]]:
    """Turn per-token BIO predictions into character spans. Tolerates I- without B-."""
    spans, cur = [], None
    for (a, b), lab, p in zip(offsets, labels, probs):
        if a == b:
            continue
        if lab == "O":
            if cur:
                spans.append(cur)
            cur = None
            continue
        tag, name = lab.split("-", 1)
        if cur and cur[2] == name and (tag == "I" or a == cur[1]):
            cur = [cur[0], b, name, max(cur[3], p)]
        else:
            if cur:
                spans.append(cur)
            cur = [a, b, name, p]
    if cur:
        spans.append(cur)
    return [tuple(s) for s in spans if s[3] >= min_score]


_WORD = re.compile(r"[^\s,;:()\[\]|\"]+")
_ADDRESS_GAP = re.compile(r"[,\s]{1,3}")


def complete_words(text: str, spans: list[Span]) -> list[Span]:
    """Grow every span to whole words and join address pieces split at a comma.

    Subword models sometimes tag only part of a word ("GAURANG SA[XENA]"), which would leave half an
    identifier readable. Added after inspecting validation errors.
    """
    words = [m.span() for m in _WORD.finditer(text)]
    grown = []
    for s in spans:
        hit = [(a, b) for a, b in words if a < s.end and s.start < b]
        a, b = min([s.start] + [w[0] for w in hit]), max([s.end] + [w[1] for w in hit])
        while b > s.end and text[b - 1] in ".'!?":
            b -= 1
        grown.append(replace(s, start=a, end=b))
    out: list[Span] = []
    for s in resolve(text, grown):
        p = out[-1] if out else None
        if p and p.label == s.label == "ADDRESS" and _ADDRESS_GAP.fullmatch(text[p.end:s.start]):
            out[-1] = replace(p, end=s.end, score=max(p.score, s.score))
        else:
            out.append(s)
    return out


@lru_cache(maxsize=1)
def _hf_model(path: str):
    from transformers import AutoModelForTokenClassification, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    model = AutoModelForTokenClassification.from_pretrained(path, local_files_only=True).eval()
    return tok, model


_SENTENCE = re.compile(r"[^\n]+?(?:(?<=[a-z0-9\])])\. (?=[A-Z])|(?=\n)|$)")


def sentences(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group()) for m in _SENTENCE.finditer(text) if m.group().strip()]


class TransformerDetector:
    """Fine-tuned transformer token classifier (DistilBERT).

    two_views=True reads the text twice: whole, then sentence by sentence, and adds the names found by the
    second pass. Reading only the whole document overlooks names that occur several times.
    Only names are taken from the second pass: on validation, the other labels added false alarms.
    """
    name = "transformer"

    def __init__(self, path: str | Path = HF_MODEL, whole_words: bool = True, two_views: bool = True):
        self.tok, self.model = _hf_model(str(path))
        self.whole_words, self.two_views = whole_words, two_views

    def _spans(self, texts: list[str]) -> list[list[Span]]:
        import torch
        out: list[list[Span]] = [[] for _ in texts]
        id2label = self.model.config.id2label
        for i in range(0, len(texts), 32):
            enc = self.tok(texts[i:i + 32], return_offsets_mapping=True, truncation=True, max_length=256, stride=48,
                           return_overflowing_tokens=True, padding=True, return_tensors="pt")
            offsets = enc.pop("offset_mapping").tolist()
            owner = enc.pop("overflow_to_sample_mapping").tolist()
            with torch.inference_mode():
                conf, ids = self.model(**enc).logits.softmax(-1).max(-1)
            for who, off, row, cf in zip(owner, offsets, ids.tolist(), conf.tolist()):
                out[i + who] += [Span(a, b, lab, p, self.name)
                                 for a, b, lab, p in decode_bio(off, [id2label[k] for k in row], cf)]
        return out

    def __call__(self, text: str) -> list[Span]:
        if not text.strip():
            return []
        found = self._spans([text])[0]
        parts = sentences(text) if self.two_views else []
        if len(parts) > 1:
            for (at, _), spans in zip(parts, self._spans([p for _, p in parts])):
                found += [replace(s, start=s.start + at, end=s.end + at) for s in spans if s.label == "PERSON"]
        return complete_words(text, found) if self.whole_words else resolve(text, found)


class HybridDetector:
    """Union of engines. Rules win label conflicts, coverage is never reduced."""

    def __init__(self, parts, name: str | None = None):
        self.parts = list(parts)
        self.name = name or "+".join(p.name for p in self.parts)
        self.priority = {"regex": 3, "transformer": 2, "spacy": 2, "presidio": 1}

    def __call__(self, text: str) -> list[Span]:
        return resolve(text, [s for p in self.parts for s in p(text)], self.priority)


def default_detector():
    """The gate's detector: rules plus the trained model."""
    parts = [RegexDetector()]
    if (HF_MODEL / "config.json").exists():
        parts.append(TransformerDetector())
    else:
        raise RuntimeError("The trained model is missing. Run: python -m veilindex.cli setup")
    return HybridDetector(parts)
