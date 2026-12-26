import logging

import streamlit as st

from modules.incident_correlator import analyse_incident
from modules.dashboard import (
    add_history,
    clean_text,
    download_json,
    get_engine,
    show_patterns,
    show_recommendations,
    show_response,
    show_suggestions,
    upload_log,
)
from modules.validation import MAX_TICKET_LENGTH, validate_ticket

st.markdown(
    "Enter a ticket and upload its related log to see how they may be connected."
)

with st.form("combined_form"):
    description = st.text_area(
        "Ticket description",
        height=120,
        max_chars=MAX_TICKET_LENGTH,
        key="combined_description",
        persist_state="session",
    )
    customer_name = st.text_input(
        "Customer name for the response (optional)",
        max_chars=80,
        key="combined_customer",
        persist_state="session",
    )
    uploaded, lines = upload_log("combined_log_file")
    submitted = st.form_submit_button(
        "Analyse ticket and log", type="primary", key="analyse_combined"
    )

description = clean_text(description, "the ticket")
customer_name = clean_text(customer_name, "the customer name")

if submitted:
    st.session_state.combined_result = None
    problem = validate_ticket(description)

    if problem:
        st.warning(problem)
    elif uploaded is None:
        st.warning("Upload a log file that can be read.")
    else:
        engine = get_engine()

        try:
            with st.spinner("Analysing the ticket and log..."):
                report = analyse_incident(
                    engine,
                    {
                        "description": description.strip(),
                        "customer_name": customer_name,
                    },
                    lines,
                )
        except Exception:
            logging.exception("Combined analysis failed")
            st.error(
                "The ticket and log could not be analysed. The terminal has the "
                "details."
            )
        else:
            st.session_state.combined_result = report
            add_history("Combined", report, report["severity"], description)

report = st.session_state.combined_result

if report:
    st.subheader("Consolidated incident report")
    with st.container(horizontal=True):
        st.metric("Overall severity", report["severity"], border=True)
        st.metric("Ticket priority", report["ticket"]["priority"], border=True)
        st.metric("Log severity", report["log_analysis"]["severity"], border=True)
        st.metric("Status", report["status"], border=True)
        st.metric("Category", report["ticket"]["category"], border=True)
    st.caption(report["severity_reason"])
    st.markdown(f"**Escalation:** {report['escalation_guidance']}")

    st.subheader("Correlated findings")
    for finding in report["correlated_findings"]:
        # Plain text, because findings quote the uploaded log.
        st.text(f"\u2022 {finding}")

    st.markdown(f"**Recommended action:** {report['recommended_action']}")

    st.subheader("Possible connections")
    if report["connections"]:
        for item in report["connections"]:
            with st.container(border=True):
                st.markdown(f"**{item['theme']}** ({item['follow_up'].lower()})")
                st.text("Ticket mentions: " + ", ".join(item["ticket_terms"]))
                st.text("Log shows: " + "; ".join(item["log_events"]))
        st.caption(
            "Connections are based on shared topics. They are leads to check, "
            "not proof of the cause. \"Check first\" means that the log event is "
            "more serious, not that the connection is more certain."
        )
    else:
        st.info(
            "No connection was found. Check that the log covers the right system "
            "and time."
        )

    show_patterns(
        report["log_analysis"]["patterns"],
        report["log_analysis"]["unclassified_count"],
    )
    show_suggestions(report["log_analysis"]["suggestions"])
    show_recommendations(report["troubleshooting_recommendations"])
    show_response(report["suggested_response"], report["report_id"])

    download_json(
        "Download consolidated report (JSON)", report, "download_combined_report"
    )
