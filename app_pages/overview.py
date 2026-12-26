import json

import pandas as pd
import streamlit as st

from modules.dashboard import HISTORY_COLUMNS, download_csv
from modules.utils import SEVERITY_ORDER

history = st.session_state.history


def clear_history():
    st.session_state.history = []


def count(kind):
    return sum(item["type"] == kind for item in history)


st.markdown(
    "Classify support tickets, search troubleshooting guides by meaning, "
    "analyse technical logs and draft replies for a person to review."
)

with st.container(horizontal=True):
    st.metric("Tickets analysed", count("Ticket"), border=True)
    st.metric("Logs analysed", count("Log"), border=True)
    st.metric("Combined reports", count("Combined"), border=True)
    st.metric(
        "Critical results",
        sum(item["severity"] == "Critical" for item in history),
        border=True,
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
st.dataframe(
    pd.DataFrame(history[::-1])[HISTORY_COLUMNS],
    column_config={
        "time_utc": "Time (UTC)",
        "type": "Type",
        "report_id": "Report",
        "severity": "Severity",
        "summary": st.column_config.TextColumn("Summary", width="large"),
    },
    hide_index=True,
    alt="Analyses in this session, newest first",
)

with st.container(horizontal=True):
    download_csv(
        "Download history (CSV)",
        history,
        HISTORY_COLUMNS,
        "analysis_history.csv",
        "history_csv",
    )
    st.download_button(
        "Download all reports (JSON)",
        data=json.dumps(
            [item["report"] for item in history], indent=4, ensure_ascii=False
        ),
        file_name="analysis_reports.json",
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        key="history_json",
    )
    st.button(
        "Clear history",
        icon=":material/delete:",
        on_click=clear_history,
        key="clear_history",
    )

st.caption("History is kept until you close or reload this browser tab.")
