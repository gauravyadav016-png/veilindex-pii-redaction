"""Document session: ingest, check, approve. Raw text stays in this browser session's memory."""
import random

import pandas as pd
import streamlit as st

from veilindex import audit
from veilindex.data_indian import TEMPLATES, Fake, add_noise, fill
from veilindex.detect import PresidioDetector, RegexDetector, default_detector
from veilindex.gate import Gate, GateError
from veilindex.ingest import IngestError
from veilindex.render import scanned_pdf
from veilindex.schema import LABELS
from veilindex.transform import STRATEGIES
from veilindex.ui import NAMES, STRATEGY_NAMES, carbon_sheet, original_sheet, sheet_title

S = st.session_state
SOURCES = {"regex": "Rules", "transformer": "Trained model", "spacy": "Trained model", "presidio": "Presidio",
           "propagated": "Repeat of a found value", "reviewer": "You"}


@st.cache_resource(show_spinner="Loading the local detector (first run only)")
def load_detector():
    return default_detector()


@st.cache_resource(show_spinner="Loading Presidio (first use only)")
def load_second_opinion():
    return PresidioDetector(0.2)  # threshold tuned on validation data


if "gate" not in S:
    S.gate, S.upload_no, S.sample_no, S.notice = Gate(load_detector()), 0, 0, None
gate: Gate = S.gate


def open_draft(make):
    try:
        for d in list(gate.drafts.values()):  # one document on the desk at a time
            d.raw, d.spans = "", []
        gate.drafts.clear()
        S.draft = make()
        S.notice = None
    except IngestError as e:
        S.draft, S.notice = None, ("error", str(e))


def sample(kind):
    rng = random.Random(1000 + S.sample_no)
    S.sample_no += 1
    fams = TEMPLATES["test"]
    text, spans = fill(rng.choice(fams[rng.choice(sorted(fams))][:1]), Fake(rng, "test"))
    if kind == "scan":
        return lambda: gate.ingest(scanned_pdf(text, "office scan", S.sample_no), "sample.pdf")
    return lambda: gate.ingest_text(add_noise(text, spans, rng, 0.006)[0], {"method": "text", "pages": 1, "warnings": []})


st.title("Check what leaves the page")
# Streamlit tables carry a CSV button. Here it would export the original values, so it is removed.
st.html("<style>[data-testid='stElementToolbar'] {display: none;}</style>")
st.write("Add a document, check what was found, then index the clean copy. Everything runs on this computer, "
         "and the original is dropped from memory once you approve it.")

with st.container(horizontal=True, vertical_alignment="bottom"):
    if st.button("Open a sample letter", icon=":material/description:", type="primary" if not S.get("draft") else "secondary"):
        with st.spinner("Finding sensitive details"):
            open_draft(sample("text"))
        st.rerun()
    if st.button("Open a sample scan", icon=":material/document_scanner:"):
        with st.spinner("Reading the scan. This takes a few seconds."):
            open_draft(sample("scan"))
        st.rerun()
    if st.button("Clear session", icon=":material/delete_sweep:", help="Drops every document, copy and search index from memory"):
        gate.reset()
        S.draft, S.notice = None, ("success", "Session cleared. No documents or index remain in memory.")
        S.upload_no += 1
        st.rerun()

up = st.file_uploader("Or add your own TXT, PDF or image", type=["txt", "pdf", "png", "jpg", "jpeg", "tif", "tiff"],
                      key=f"up{S.upload_no}", help="Up to 15 MB and 25 pages. Low-confidence scans are refused.")
if up is not None:
    data, name = up.getvalue(), up.name
    with st.spinner("Reading the document and finding sensitive details"):
        open_draft(lambda: gate.ingest(data, name))
    del data, name
    S.upload_no += 1  # a new widget key makes Streamlit discard the uploaded bytes and filename
    st.rerun()

if S.notice:
    getattr(st, S.notice[0])(S.notice[1])

draft = S.get("draft")
if not draft or not draft.raw:
    if gate.documents:
        st.info(f"{len(gate.documents)} document{'s' if len(gate.documents) > 1 else ''} indexed. Open Search to ask a question, or add another document.")
    st.stop()

locked = bool(gate.documents)
strategy = st.segmented_control("How to replace sensitive details", [s for s in STRATEGY_NAMES if s != "raw"], default=gate.strategy,
                                format_func=STRATEGY_NAMES.get, disabled=locked,
                                help="Fixed after the first document is indexed. Clear the session to change it.")
if strategy and strategy != gate.strategy and not locked:
    gate.set_strategy(strategy)
    draft.reviewed = False
about = STRATEGIES[gate.strategy].split(": ", 1)[1]
st.caption(about[0].upper() + about[1:])

clean = gate.preview(draft)
second = st.toggle("Ask Presidio for a second opinion", help="Adds an independent engine to the re-scan. It catches most of what the main detector misses, "
                   "and it also flags many harmless words.")
rep = audit.report(draft.raw, draft.spans, clean, [RegexDetector(), gate.detector] + ([load_second_opinion()] if second else []))
left, right = st.columns(2, gap="medium")
with left:
    conf = draft.info.get("ocr_confidence")
    how = f"read by OCR, {conf:.0%} confidence" if conf else "in memory only"
    st.html(sheet_title("Original", how) + original_sheet(draft.raw, draft.spans))
with right:
    st.html(sheet_title("Copy to be indexed", "nothing else is stored") + carbon_sheet(clean, rep["residual"]))
for w in draft.info.get("warnings", []):
    st.warning(w, icon=":material/visibility:")

st.header("Privacy report")
a, b, c, d = st.columns(4)
a.metric("Details replaced", rep["detected"])
b.metric("Share of text hidden", f"{rep['masked_char_share']:.0%}")
c.metric("Needs a second look", rep["low_confidence"], help="Detections with low confidence, shown with a dashed underline")
d.metric("Possible misses", len(rep["residual"]), help="Found by re-scanning the clean copy. Shown in red on the copy.")
if rep["residual"]:
    st.warning("The re-scan flagged text in the copy, shown in red. Hide it below if it is sensitive.", icon=":material/search_insights:")
st.caption("The re-scan is an estimate. It cannot see a detail that every detector misses, so your check matters.")

fix, found = st.columns([2, 3], gap="large")
with fix:
    st.subheader("Hide something that was missed")
    with st.form("add", clear_on_submit=True):
        val = st.text_input("Exact text to hide", autocomplete="off")
        lab = st.selectbox("Category", LABELS, format_func=NAMES.get)
        if st.form_submit_button("Hide it everywhere"):
            try:
                n = draft.add_value(val, lab)
                S.notice = ("success", f"Hidden in {n} place{'s' if n != 1 else ''}.") if n else ("warning", "That text is not in the document. Check the spelling.")
                st.rerun()
            except GateError as e:
                st.error(str(e))
with found:
    st.subheader("What was found")
    table = pd.DataFrame([{"Hide": True, "Text": draft.raw[s.start:s.end], "Category": NAMES[s.label],
                           "Confidence": s.score, "Found by": ", ".join(SOURCES.get(x, x) for x in s.source.split("+"))} for s in draft.spans],
                         columns=["Hide", "Text", "Category", "Confidence", "Found by"])
    key = f"t{draft.doc_id}{hash(tuple(draft.spans))}"
    edited = st.data_editor(table, hide_index=True, width="stretch", key=key, disabled=["Text", "Category", "Confidence", "Found by"],
                            column_config={"Hide": st.column_config.CheckboxColumn(help="Untick a false alarm to keep the text", width="small"),
                                           "Confidence": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    off = [i for i, v in enumerate(edited["Hide"]) if not v]
    if off:
        draft.remove(off[0])
        st.rerun()

st.divider()
ok = st.checkbox("I have compared both sheets and the copy is safe to index", key=f"ok{key}{gate.strategy}")
draft.reviewed = ok
with st.container(horizontal=True):
    if st.button("Index the clean copy", type="primary", disabled=not ok, icon=":material/check:"):
        doc = gate.approve(draft)
        S.draft, S.notice = None, ("success", f"Indexed as {doc.doc_id}. The original has been dropped from memory.")
        st.rerun()
    st.download_button("Save the clean copy as text", clean, file_name="clean-copy.txt", mime="text/plain", disabled=not ok, on_click="ignore")
