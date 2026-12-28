"""Render synthetic documents to page images / PDFs for OCR tests and the demo. Synthetic text only."""
from __future__ import annotations

import io
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# level: (dots per inch, skew in degrees, blur radius, noise standard deviation)
LEVELS = {"clean": (150, 0.0, 0.0, 0), "office scan": (110, 0.6, 0.6, 10), "poor photocopy": (80, 1.0, 0.8, 22)}


def page_image(text: str, level: str = "clean", seed: int = 0) -> Image.Image:
    dpi, skew, blur, noise = LEVELS[level]
    w, h = int(8.27 * dpi), int(11.69 * dpi)
    img = Image.new("L", (w, h), 255)
    try:
        font = ImageFont.truetype("arial.ttf", int(dpi * 0.155))
    except OSError:
        font = ImageFont.load_default(size=int(dpi * 0.155))
    y, d = int(dpi * 0.8), ImageDraw.Draw(img)
    for para in text.split("\n"):
        for line in textwrap.wrap(para, 78) or [""]:
            d.text((int(dpi * 0.8), y), line, fill=20, font=font)
            y += int(dpi * 0.235)
    rng = np.random.default_rng(seed)
    if skew:
        img = img.rotate(float(rng.uniform(-skew, skew)), fillcolor=255, resample=Image.BICUBIC)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        img = Image.fromarray(np.clip(np.asarray(img, float) + rng.normal(0, noise, (h, w)), 0, 255).astype("uint8"))
    return img


def scanned_pdf(text: str, level: str = "office scan", seed: int = 0) -> bytes:
    buf = io.BytesIO()
    page_image(text, level, seed).convert("RGB").save(buf, "PDF", resolution=LEVELS[level][0])
    return buf.getvalue()


def text_pdf(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)
    t = c.beginText(56, 780)
    t.setFont("Helvetica", 11)
    for para in text.split("\n"):
        for line in textwrap.wrap(para, 85) or [""]:
            t.textLine(line)
    c.drawText(t)
    c.showPage()
    c.save()
    return buf.getvalue()
