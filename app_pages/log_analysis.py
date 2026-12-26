import logging

import streamlit as st

from modules.dashboard import (
    ENTRY_COLUMNS,
    add_history,
    download_csv,
    download_json,
    show_entries,
    show_log_counts,
    show_patterns,
    show_suggestions,
    upload_log,
)
from modules.log_analyser import LogAnalyser
from modules.masking import remove_invisible

st.markdown(
    "Upload a technical log to find errors, recurring failures and suggested fixes."
)


def hide_result_of_removed_file():
    if st.session_state.log_file is None:
        st.session_state.log_result = None


uploaded, lines = upload_log("log_file", on_change=hide_result_of_removed_file)

if uploaded is not None:
    current = st.session_state.log_result

    # Changing a filter reruns the page, so each upload is analysed only once.
    if current is None or current["file_id"] != uploaded.file_id:
        try:
            report = LogAnalyser().analyse_logs(lines)
            file_name, _ = remove_invisible(uploaded.name)
        except Exception:
            logging.exception("Log analysis failed")
            st.session_state.log_result = None
            st.error("The log could not be analysed. The terminal has the details.")
        else:
            st.session_state.log_result = {
                "file_id": uploaded.file_id,
                "file_name": file_name,
                "report": report,
            }
            add_history("Log", report, report["severity"], file_name)
elif st.session_state.get("log_file") is not None:
    # The file that is on screen now was rejected, so hide the older result.
    st.session_state.log_result = None

result = st.session_state.log_result

if result:
    report = result["report"]

    st.subheader("Results")
    # Plain text, because the name comes from the uploaded file.
    st.text(f"File: {result['file_name']}")
    show_log_counts(report)
    show_patterns(report["patterns"], report["unclassified_count"])
    show_suggestions(report["suggestions"])
    entries = show_entries(report, "log")

    with st.container(horizontal=True):
        download_json(
            "Download log report (JSON)", report, "download_log_report"
        )
        download_csv(
            "Download shown entries (CSV)",
            entries,
            ENTRY_COLUMNS,
            f"{report['report_id']}.csv",
            "download_log_csv",
        )
