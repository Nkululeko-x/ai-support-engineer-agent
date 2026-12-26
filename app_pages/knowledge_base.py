import logging

import pandas as pd
import streamlit as st

from modules.dashboard import get_engine, load_guides, show_recommendations
from modules.utils import safe_rows

sections = load_guides()

st.markdown(
    "Describe a problem in your own words. The search compares meaning, so the "
    "guide doesn't need to contain the same words."
)

with st.form("search_form"):
    query = st.text_input(
        "Problem to search for",
        placeholder="Example: terrible lag and high ping when gaming",
        max_chars=500,
        key="kb_query",
        persist_state="session",
    )
    submitted = st.form_submit_button("Search", type="primary", key="kb_search")

if submitted:
    if query.strip():
        engine = get_engine()
        try:
            st.session_state.search_result = engine.knowledge_base.search(
                query, limit=5
            )
        except Exception:
            logging.exception("Search failed")
            st.session_state.search_result = None
            st.error("The search did not work. The terminal has the details.")
    else:
        st.session_state.search_result = None
        st.warning("Enter a problem to search for.")

if st.session_state.search_result is not None:
    show_recommendations(st.session_state.search_result)

st.subheader("All guides")

if sections:
    st.caption(f"{len(sections)} issues in {len({s['source'] for s in sections})} files")
    st.dataframe(
        pd.DataFrame(safe_rows(sections, ["title", "guide", "source"])),
        column_config={
            "title": st.column_config.TextColumn("Issue", width="large"),
            "guide": "Guide",
            "source": "File",
        },
        hide_index=True,
        alt="Issues covered by the knowledge base, with the file for each",
    )
elif sections is not None:
    st.warning("No troubleshooting guides were found in data/knowledge_base.")
