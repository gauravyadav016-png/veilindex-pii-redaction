"""VeilIndex dashboard. Run with run.bat or: streamlit run app.py"""
import streamlit as st

import veilindex  # noqa: F401  (sets offline mode before any model library loads)
from veilindex.ui import CSS

st.set_page_config(page_title="VeilIndex", page_icon=":material/content_copy:", layout="wide")
st.html(CSS)
pages = [
    st.Page("app_pages/review.py", title="Review", icon=":material/draft:", default=True),
    st.Page("app_pages/search.py", title="Search", icon=":material/search:"),
]
page = st.navigation(pages, position="hidden")
with st.container(horizontal=True):  # the built-in menu covers the page on phones, so links are always visible
    for p in pages:
        st.page_link(p)
page.run()
