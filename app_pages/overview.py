import json

import pandas as pd
import streamlit as st

from modules.dashboard import (
    HISTORY_COLUMNS,
    download_csv,
    filter_history,
    show_history,
)
from modules.knowledge_base import read_guides
from modules.utils import SEVERITY_ORDER

history = st.session_state.history


def clear_history():
    st.session_state.history = []


def show_credit():
    st.divider()
    st.markdown("Created by **Nkululeko Xelwa**", text_alignment="center")


def count(*kinds):
    return sum(item["type"] in kinds for item in history)


def count_errors(item):
    if item["type"] == "Log":
        return item["report"]["error_count"]
    if item["type"] == "Combined":
        return item["report"]["log_analysis"]["error_count"]
    return 0


st.markdown(
    "Classify support tickets, search troubleshooting guides by meaning, "
    "analyse technical logs and draft responses for a person to review."
)

with st.container(horizontal=True):
    st.metric("Tickets analysed", count("Ticket", "Combined"), border=True)
    st.metric("Logs analysed", count("Log", "Combined"), border=True)
    st.metric(
        "Critical incidents",
        sum(item["severity"] == "Critical" for item in history),
        border=True,
    )
    st.metric("Errors detected", sum(map(count_errors, history)), border=True)
    st.metric("Knowledge-base issues", len(read_guides()), border=True)

st.caption(
    "Totals are for this session. A combined analysis counts as one ticket and one "
    "log, and analysing the same log again counts its errors again."
)

if not history:
    st.info(
        "Nothing has been analysed in this session yet. Open one of the pages "
        "below to start."
    )
    with st.container(horizontal=True):
        st.page_link("app_pages/ticket_analysis.py")
        st.page_link("app_pages/log_analysis.py")
        st.page_link("app_pages/combined_analysis.py")
    show_credit()
    st.stop()

severities = pd.DataFrame({
    "Severity": SEVERITY_ORDER,
    "Analyses": [
        sum(item["severity"] == level for item in history)
        for level in SEVERITY_ORDER
    ],
})

st.subheader("Results by severity")
st.echarts_chart(
    {
        "tooltip": {},
        "dataset": {"source": severities},
        "xAxis": {"type": "category"},
        "yAxis": {"minInterval": 1},
        "series": [{"type": "bar", "barMaxWidth": 64, "label": {"show": True, "position": "top"}}],
    },
    height=240,
    alt="Number of analyses in this session for each severity",
)

st.subheader("History for this session")
items = filter_history("overview_severities")

if items:
    show_history(items)
else:
    st.info("No analyses match the selected severities.")

with st.container(horizontal=True):
    download_csv(
        "Download history (CSV)",
        items,
        HISTORY_COLUMNS,
        "analysis_history.csv",
        "history_csv",
    )
    st.download_button(
        "Download reports (JSON)",
        data=json.dumps(
            [item["report"] for item in items], indent=4, ensure_ascii=False
        ),
        file_name="analysis_reports.json",
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        disabled=not items,
        key="history_json",
    )
    st.button(
        "Clear history",
        icon=":material/delete:",
        on_click=clear_history,
        key="clear_history",
    )

st.caption("History is kept until you close or reload this browser tab.")
show_credit()
