"""Shared dashboard pieces: the carbon-copy document view and chart defaults."""
from __future__ import annotations

import html
import re

from .schema import Span

# Five families keep the colours distinguishable; the label text carries the exact category.
FAMILY = {"PERSON": "#2a5bd7", "ADDRESS": "#c2410c", "EMAIL": "#c2410c", "PHONE": "#c2410c",
          "DOB": "#0f8a6d", "GOV_ID": "#0f8a6d", "RECORD_ID": "#0f8a6d", "FINANCIAL": "#a3348f",
          "NETWORK": "#8a6a00", "CREDENTIAL": "#8a6a00"}
NAMES = {"PERSON": "Name", "ADDRESS": "Address", "EMAIL": "Email", "PHONE": "Phone", "DOB": "Birth date",
         "FINANCIAL": "Financial", "GOV_ID": "Government ID", "RECORD_ID": "Record number",
         "NETWORK": "Network address", "CREDENTIAL": "Credential"}
STRATEGY_NAMES = {"mask": "Blanket mask", "alias": "Document aliases", "typed": "Category labels",
                  "context": "Contextual redaction", "keyed": "Session-keyed aliases", "raw": "Original text"}
INK, CARBON, MUTED, GRID = "#171A2B", "#2B3A8C", "#5B6178", "#E3E6F0"

CSS = """
<style>
.block-container {max-width: 1240px; padding-top: 1.6rem;}
header[data-testid='stHeader'] {display: none;}
h1 {font-weight: 700 !important; letter-spacing: -0.02em; font-size: 2.1rem !important;}
h2 {font-size: 1.35rem !important;} h3 {font-size: 1.08rem !important;}
.sheet {font-family: 'Atkinson Mono', monospace; font-size: .92rem; line-height: 1.85; white-space: pre-wrap;
  overflow-wrap: anywhere; padding: 1.25rem 1.4rem; max-height: 34rem; overflow-y: auto; border: 1px solid #C9CFE4;}
.sheet.top {background: #fff; color: #171A2B; border-radius: 4px 4px 0 0;}
/* The second sheet of a carbon pad: tinted paper, blue impression, perforated tear-off edge. */
.sheet.carbon {background: #E6EBFB; color: #26357F; border: none; border-top: 3px dotted #fff; outline: 1px solid #B9C4EE;}
.sheet:focus-visible {outline: 3px solid #2B3A8C; outline-offset: 2px;}
.hit {border-bottom: 2.5px solid var(--c); background: color-mix(in srgb, var(--c) 11%, white); padding: 1px 2px;}
.hit small {font-family: 'Atkinson Next', sans-serif; font-size: .7rem; color: var(--c); margin-left: 5px; font-weight: 600; white-space: nowrap;}
.hit.unsure {border-bottom-style: dashed;}
.token {background: #26357F; color: #fff; padding: 1px 6px; border-radius: 2px;}
.residual {background: #FFE3E0; color: #8C1D13; border-bottom: 2.5px solid #C4291C; padding: 1px 2px;}
.sheet-title {display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; font-weight: 600; margin-bottom: .4rem;}
.sheet-title span {font-weight: 400; color: #5B6178; font-size: .9rem;}
.finding {font-size: 1.12rem; line-height: 1.6; max-width: 68ch; margin: 0 0 1rem;}
.rank {border-left: 4px solid #C9CFE4; padding: .35rem .8rem; margin-bottom: .5rem; font-size: .9rem; line-height: 1.5;}
.rank.right {border-left-color: #0f8a6d; background: #F0F8F6;}
.rank b {font-weight: 600;}
[data-testid="stMetricValue"] {font-size: 1.55rem;}
@media (max-width: 640px) {.sheet {padding: .9rem; font-size: .86rem; max-height: 24rem;} h1 {font-size: 1.6rem !important;}}
@media (prefers-reduced-motion: reduce) {* {transition: none !important; animation: none !important;}}
</style>
"""
_TOKEN = re.compile(r"\[[^\[\]\n]{1,40}\]")


def original_sheet(text: str, spans: list[Span]) -> str:
    out, pos = [], 0
    for s in spans:
        out.append(html.escape(text[pos:s.start]))
        unsure = " unsure" if s.score < 0.7 else ""
        out.append(f'<span class="hit{unsure}" style="--c:{FAMILY[s.label]}">{html.escape(text[s.start:s.end])}'
                   f"<small>{NAMES[s.label]}</small></span>")
        pos = s.end
    out.append(html.escape(text[pos:]))
    return f'<div class="sheet top" tabindex="0" role="region" aria-label="Original text with detections">{"".join(out)}</div>'


def carbon_sheet(text: str, residual: list[Span] = ()) -> str:
    marks = [(m.start(), m.end(), "token") for m in _TOKEN.finditer(text)]
    marks += [(s.start, s.end, "residual") for s in residual]
    out, pos = [], 0
    for a, b, cls in sorted(marks):
        if a < pos:
            continue
        out += [html.escape(text[pos:a]), f'<span class="{cls}">{html.escape(text[a:b])}</span>']
        pos = b
    out.append(html.escape(text[pos:]))
    return f'<div class="sheet carbon" tabindex="0" role="region" aria-label="Copy that will be indexed">{"".join(out)}</div>'


def sheet_title(left: str, right: str) -> str:
    return f'<div class="sheet-title">{html.escape(left)}<span>{html.escape(right)}</span></div>'
