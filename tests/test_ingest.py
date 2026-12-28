import io

import pytest

from veilindex import ingest
from veilindex.ingest import IngestError, extract
from veilindex.render import page_image, scanned_pdf, text_pdf

TEXT = "Name: Omkar Hegde\nPAN: ABCXY1234K\nMobile: +91 51234 56789"


def test_txt_and_text_pdf():
    assert extract(TEXT.encode(), "a.txt").text == TEXT
    r = extract(text_pdf(TEXT), "a.pdf")
    assert r.method == "pdf-text" and "ABCXY1234K" in r.text


def test_scanned_pdf_uses_ocr():
    r = extract(scanned_pdf(TEXT, "clean"), "scan.pdf")
    assert r.method == "ocr" and r.ocr_confidence > 0.8
    assert "ABCXY1234K" in r.text and "Omkar Hegde" in r.text


@pytest.mark.parametrize("data,name,msg", [
    (b"", "a.txt", "empty"), (b"\xff\xfe\x00bad", "a.txt", "UTF-8"), (b"MZ\x90", "a.exe", "Unsupported"),
    (b"%PDF-1.7 broken", "a.pdf", "damaged"), (b"   \n ", "a.txt", "No readable"), (b"a\x00b", "a.txt", "binary"),
    (b"not an image", "a.png", "image"), (b"x", "noextension", "Unsupported"),
])
def test_fails_closed(data, name, msg):
    with pytest.raises(IngestError, match=msg):
        extract(data, name)


def test_limits(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_BYTES", 10)
    with pytest.raises(IngestError, match="larger"):
        extract(b"x" * 11, "a.txt")
    monkeypatch.setattr(ingest, "MAX_BYTES", 10**7)
    monkeypatch.setattr(ingest, "MAX_PAGES", 0)
    with pytest.raises(IngestError, match="limit"):
        extract(text_pdf(TEXT), "a.pdf")


def test_encrypted_pdf_refused():
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, encrypt=StandardEncryption("user", "owner"))
    c.drawString(50, 700, TEXT)
    c.save()
    with pytest.raises(IngestError, match="encrypted"):
        extract(buf.getvalue(), "a.pdf")


def test_low_confidence_scan_is_blocked(monkeypatch):
    monkeypatch.setattr(ingest, "ocr_image", lambda img: ("Name: Omkar", 0.55))
    buf = io.BytesIO()
    page_image(TEXT).save(buf, "PNG")
    with pytest.raises(IngestError, match="confidence"):
        extract(buf.getvalue(), "a.png")


def test_errors_never_echo_content():
    with pytest.raises(IngestError) as e:
        extract(b"\xffsecret Omkar", "Omkar-Hegde.txt")
    assert "Omkar" not in str(e.value)
