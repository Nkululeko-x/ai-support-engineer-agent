import json

import streamlit as st

from modules.dashboard import (
    HISTORY_COLUMNS,
    download_csv,
    download_json,
    filter_history,
    show_history,
)

if not st.session_state.history:
    st.info(
        "There are no reports in this session yet. Analyse a ticket or a log to "
        "create one."
    )
    st.stop()

items = filter_history("report_severities")

if not items:
    st.info("No reports match the selected severities.")
    st.stop()

show_history(items)

with st.container(horizontal=True):
    download_csv(
        "Download this list (CSV)",
        items,
        HISTORY_COLUMNS,
        "incident_reports.csv",
        "reports_csv",
    )
    st.download_button(
        "Download these reports (JSON)",
        data=json.dumps(
            [item["report"] for item in items], indent=4, ensure_ascii=False
        ),
        file_name="incident_reports.json",
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        key="reports_json",
    )

by_id = {item["report_id"]: item for item in items}

st.subheader("Open a report")
choice = st.selectbox(
    "Report",
    list(by_id),
    format_func=lambda key: f"{key}: {by_id[key]['summary']}",
    key="report_choice",
)
item = by_id[choice]
report = item["report"]

with st.container(horizontal=True):
    st.metric("Type", item["type"], border=True)
    st.metric("Severity", item["severity"], border=True)
    st.metric("Status", report["status"], border=True)

# Plain text, because these lines can quote a ticket or a log.
if item["type"] == "Log":
    st.text(report["severity_reason"])
else:
    if item["type"] == "Combined":
        for finding in report["correlated_findings"]:
            st.text(f"\u2022 {finding}")
        st.markdown(f"**Recommended action:** {report['recommended_action']}")
    st.markdown(f"**Escalation:** {report['escalation_guidance']}")

download_json("Download this report (JSON)", report, "report_json")

with st.expander("View the report data"):
    st.json(report)
