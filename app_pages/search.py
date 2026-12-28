"""Search over documents approved in this session."""
import streamlit as st

from veilindex.gate import GateError
from veilindex.ui import STRATEGY_NAMES, carbon_sheet, sheet_title

S = st.session_state
st.title("Search the clean copies")
gate = S.get("gate")
if gate is None or not gate.documents:
    st.write("Nothing is indexed in this session yet. Approve a document first, then ask about it here.")
    if st.button("Go to Review", type="primary"):
        st.switch_page("app_pages/review.py")
    st.stop()

n = len(gate.documents)
st.write(f"{n} document{'s' if n > 1 else ''} indexed. Your question passes through the same detector before it is searched, so names in it are hidden too.")
with st.form("q"):
    q = st.text_input("Question", placeholder="Which application is waiting for police verification?", autocomplete="off", max_chars=1000)
    mode = st.segmented_control("Match by", ["dense", "bm25", "hybrid"], default="dense",
                                format_func={"hybrid": "Meaning and keywords", "dense": "Meaning", "bm25": "Keywords"}.get)
    go = st.form_submit_button("Search", type="primary")
if go and q.strip():
    try:
        safe, hits = gate.search(q, 5, mode or "dense")
    except GateError as e:
        st.error(str(e))
        st.stop()
    st.html(sheet_title("What was actually searched", STRATEGY_NAMES[gate.strategy]) + carbon_sheet(safe))
    if not hits:
        st.info("No passage shares a word with that question. Try matching by meaning.")
    for i, (doc_id, score, text) in enumerate(hits, 1):
        st.html(sheet_title(f"{i}. {doc_id}", f"score {score:.3f}") + carbon_sheet(text))
