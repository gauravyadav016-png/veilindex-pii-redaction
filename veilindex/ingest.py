"""Local text extraction with hard bounds. Anything uncertain fails closed."""
from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from functools import lru_cache

MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 25
MAX_CHARS = 200_000
MAX_SECONDS = 180
MAX_PIXELS = 40_000_000
MIN_TEXT_CHARS = 20          # a page with less embedded text than this is treated as scanned
MIN_OCR_CONFIDENCE = 0.80    # mean line confidence below this blocks the document


class IngestError(ValueError):
    """Raised with a message that is safe to display: it never contains document content."""


@dataclass
class Extracted:
    text: str
    pages: int
    method: str                       # text | pdf-text | ocr | mixed
    ocr_confidence: float | None = None
    warnings: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _ocr_engine():
    import logging

    from rapidocr import RapidOCR
    logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return RapidOCR()


def lines_from_boxes(boxes, texts) -> str:
    """Rebuild reading order: group boxes whose vertical centres are close, then sort left to right."""
    items = []
    for b, t in zip(boxes, texts):
        ys, xs = [p[1] for p in b], [p[0] for p in b]
        items.append((sum(ys) / len(ys), min(xs), max(ys) - min(ys), t))
    items.sort()
    rows: list[list[tuple]] = []
    for it in items:
        if rows and abs(it[0] - rows[-1][0][0]) < 0.5 * max(it[2], rows[-1][0][2]):
            rows[-1].append(it)
        else:
            rows.append([it])
    return "\n".join(" ".join(t[3] for t in sorted(r, key=lambda r: r[1])) for r in rows)


def ocr_image(image) -> tuple[str, float]:
    import numpy as np
    res = _ocr_engine()(np.asarray(image.convert("RGB")))
    if res is None or res.txts is None or not len(res.txts):
        return "", 0.0
    weights = [max(1, len(t)) for t in res.txts]
    conf = sum(s * w for s, w in zip(res.scores, weights)) / sum(weights)
    return lines_from_boxes(res.boxes, res.txts), float(conf)


def extract(data: bytes, filename: str) -> Extracted:
    if not data:
        raise IngestError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise IngestError(f"The file is larger than the {MAX_BYTES // 2**20} MB limit.")
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if data[:5] == b"%PDF-":
        out = _pdf(data)
    elif ext in ("png", "jpg", "jpeg", "tif", "tiff"):
        out = _image(data)
    elif ext == "txt":
        out = _txt(data)
    else:
        raise IngestError("Unsupported file type. Use a TXT, PDF, PNG, JPG or TIFF file.")
    out.text = out.text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not any(c.isalnum() for c in out.text):
        raise IngestError("No readable text was found, so the document was not accepted.")
    if len(out.text) > MAX_CHARS:
        raise IngestError(f"The document has more than {MAX_CHARS:,} characters.")
    return out


def _txt(data: bytes) -> Extracted:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise IngestError("The text file is not valid UTF-8. Save it as UTF-8 and try again.") from None
    if "\x00" in text:
        raise IngestError("The file looks binary, not text.")
    return Extracted(text, 1, "text")


def _check_conf(confs: list[float]) -> float | None:
    if not confs:
        return None
    if min(confs) < MIN_OCR_CONFIDENCE:
        raise IngestError(f"A page was read with only {min(confs):.0%} confidence (minimum "
                          f"{MIN_OCR_CONFIDENCE:.0%}). Identifiers could be misread, so the document was not accepted. "
                          "Try a sharper scan.")
    return sum(confs) / len(confs)


def _image(data: bytes) -> Extracted:
    from PIL import Image, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise IngestError("The image has too many pixels to process safely.")
        if getattr(img, "n_frames", 1) > 1:
            raise IngestError("Multi-page TIFF files are not supported. Convert the file to PDF.")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise IngestError("The image could not be opened.") from None
    text, conf = ocr_image(img)
    return Extracted(text, 1, "ocr", _check_conf([conf]), ["Text came from OCR. Check every identifier."])


def _pdf(data: bytes) -> Extracted:
    import pypdfium2 as pdfium
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        locked = "password" in str(e).lower()
        raise IngestError("The PDF is encrypted. Remove the password first." if locked
                          else "The PDF is damaged and could not be opened.") from None
    try:
        n, start = len(pdf), time.monotonic()
        if n > MAX_PAGES:
            raise IngestError(f"The PDF has {n} pages. The limit is {MAX_PAGES}.")
        parts, confs, methods, warnings = [], [], set(), []
        for i in range(n):
            if time.monotonic() - start > MAX_SECONDS:
                raise IngestError(f"Processing took longer than {MAX_SECONDS} seconds and was stopped.")
            page = pdf[i]
            text = page.get_textpage().get_text_bounded()
            # An image on a page that also has text can hide identifiers from text extraction.
            w, h = page.get_size()
            img_area = 0.0
            for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=4):
                l, b, r, t = obj.get_bounds() if hasattr(obj, "get_bounds") else obj.get_pos()
                img_area = max(img_area, abs((r - l) * (t - b)) / max(1.0, w * h))
            if len("".join(text.split())) >= MIN_TEXT_CHARS and img_area < 0.25:
                parts.append(text)
                methods.add("pdf-text")
                if img_area > 0.01:
                    warnings.append(f"Page {i + 1} contains a small image whose text was not read.")
                continue
            scale = min(200 / 72, (MAX_PIXELS / max(1.0, w * h)) ** 0.5)
            t2, conf = ocr_image(page.render(scale=scale).to_pil())
            if not t2.strip():
                warnings.append(f"Page {i + 1} appears blank.")
                continue
            parts.append(t2)
            confs.append(conf)
            methods.add("ocr")
        if "ocr" in methods:
            warnings.append("Some text came from OCR. Check every identifier.")
        method = "mixed" if len(methods) > 1 else (methods.pop() if methods else "pdf-text")
        return Extracted("\n\n".join(parts), n, method, _check_conf(confs), warnings)
    finally:
        pdf.close()
