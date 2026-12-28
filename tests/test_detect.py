import random

import pytest

from veilindex.checksums import gstin_check, gstin_ok, luhn_append, luhn_ok, verhoeff_append, verhoeff_ok
from veilindex.data_indian import Fake
from veilindex.detect import RegexDetector, complete_words, decode_bio, sentences
from veilindex.schema import Span, resolve


def test_checksums_known_vectors():
    assert verhoeff_ok("2363") and not verhoeff_ok("2364")
    assert luhn_ok("4242424242424242") and not luhn_ok("4242424242424241")
    assert gstin_ok("27AAPFU0939F1ZV") and not gstin_ok("27AAPFU0939F1ZW")
    n = verhoeff_append("01234567890")
    assert sum(verhoeff_ok(n[:-1] + str(d)) for d in range(10)) == 1
    assert luhn_ok(luhn_append("400000123456789"))
    assert gstin_check("27AAPFU0939F1Z") == "V"


def test_generated_ids_cannot_be_real():
    f = Fake(random.Random(1), "test")
    for _ in range(300):
        assert f.aadhaar().replace(" ", "")[0] in "01"      # UIDAI never issues 0 or 1
        assert f.pan()[3] in "XZQ"                            # not a PAN holder type
        assert int(f.gstin()[:2]) > 40                        # above every state code
        assert f.passport()[0] in "QXZ"
        assert f.licence()[2:4] == "00"
        assert "".join(c for c in f.phone() if c.isdigit())[-10] == "5"


@pytest.mark.parametrize("text,sub,value", [
    ("PAN: ABCXY1234K.", "PAN", "ABCXY1234K"),
    ("Aadhaar 0123 4567 8901 on file", "AADHAAR", "0123 4567 8901"),
    ("pay priya21@okveil today", "UPI", "priya21@okveil"),
    ("mail a.b@example.com now", "EMAIL", "a.b@example.com"),
    ("Mobile +91 51234 56789", "PHONE", "+91 51234 56789"),
    ("Voter ID XAB1234567", "VOTER_ID", "XAB1234567"),
    ("Passport no Q1234567", "PASSPORT", "Q1234567"),
    ("DL MH00 20111234567", "DRIVING_LICENCE", "MH00 20111234567"),
    ("IFSC VEIL0123456", "IFSC", "VEIL0123456"),
    ("Date of birth: 12/03/1980", "DOB", "12/03/1980"),
    ("card 4000 0012 3456 7899", "CARD", "4000 0012 3456 7899"),
    ("host 10.20.30.40 down", "IPV4", "10.20.30.40"),
])
def test_regex_formats(regex, text, sub, value):
    hits = [(s.subtype, text[s.start:s.end]) for s in regex(text)]
    assert (sub, value) in hits


@pytest.mark.parametrize("text", ["Order ORD123456789012 shipped", "Invoice dated 12 March 2024", "Total Rs 45,000",
                                  "Version 1.2.3 released", "Matter 45/2024", ""])
def test_regex_ignores_lookalikes(regex, text):
    assert regex(text) == []


def test_broken_check_digit_is_still_redacted():
    text = "Aadhaar: 0123 4567 8900"  # check digit fails, as after an OCR misread
    assert not verhoeff_ok("012345678900")
    assert RegexDetector()(text) and not RegexDetector(strict_checksum=True)(text)


def test_resolve_never_uncovers_a_character():
    rng = random.Random(3)
    text = "abcdefghij" * 6
    for _ in range(300):
        spans = []
        for _ in range(rng.randint(1, 8)):
            a = rng.randrange(0, 55)
            spans.append(Span(a, rng.randint(a + 1, 60), rng.choice(["PERSON", "EMAIL"]), rng.random(), rng.choice("xyz")))
        out = resolve(text, spans)
        want = {i for s in spans for i in range(s.start, s.end)}
        assert want == {i for s in out for i in range(s.start, s.end)}
        assert all(p.end <= q.start for p, q in zip(out, out[1:]))


def test_decode_bio():
    offs = [(0, 0), (0, 3), (4, 7), (8, 9), (0, 0)]
    assert decode_bio(offs, ["O", "B-PERSON", "I-PERSON", "O", "O"], [1] * 5) == [(0, 7, "PERSON", 1)]
    assert decode_bio(offs, ["O", "I-DOB", "B-PERSON", "O", "O"], [1] * 5) == [(0, 3, "DOB", 1), (4, 7, "PERSON", 1)]


def test_trained_detector_on_unseen_layout(detector):
    text = "Hello, this is Omkar Hegde. My PAN is ABCXY1234K and you can mail omkar@example.com."
    got = {text[s.start:s.end] for s in detector(text)}
    assert {"Omkar Hegde", "ABCXY1234K", "omkar@example.com"} <= got


def test_partial_words_are_completed():
    t = "GAURANG SAXENA, Flat 4, Kochi, 682061. Mail balaji52@okveil."
    a = t.index("XENA")
    got = complete_words(t, [Span(0, 7, "PERSON"), Span(a, a + 4, "PERSON"), Span(16, 29, "ADDRESS"), Span(31, 37, "ADDRESS"),
                             Span(t.index("alaji"), t.index("alaji") + 6, "FINANCIAL")])
    assert [t[s.start:s.end] for s in got] == ["GAURANG SAXENA", "Flat 4, Kochi, 682061", "balaji52@okveil"]


def test_sentences_keep_offsets():
    t = "Name: A. Rao\nPaid Rs 5. She left. Dr. X came\n\nEnd"
    assert all(t[a:a + len(p)] == p for a, p in sentences(t))
    assert "".join(p for _, p in sentences(t)).replace("\n", "") == t.replace("\n", "")


@pytest.mark.parametrize("n", [1, 4, 8])
def test_repeated_name_is_found_every_time(detector, n):
    t = "CASE FILE\n" + "".join(f"Step {i}: the form was signed by Tanmay Mahapatra.\n" for i in range(n))
    hits = [s for s in detector(t) if t[s.start:s.end] == "Tanmay Mahapatra"]
    assert len(hits) == n
