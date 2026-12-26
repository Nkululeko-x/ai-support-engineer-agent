import logging

import streamlit as st

from modules.dashboard import (
    add_history,
    download_json,
    get_engine,
    show_recommendations,
    show_response,
)
from modules.incident_report import generate_incident_report
from modules.validation import MAX_TICKET_LENGTH, validate_ticket

with st.form("ticket_form"):
    description = st.text_area(
        "Ticket description",
        placeholder=(
            "Example: Customer reports intermittent internet connection and "
            "frequent disconnections."
        ),
        height=150,
        max_chars=MAX_TICKET_LENGTH,
        key="ticket_description",
        persist_state="session",
    )
    customer_name = st.text_input(
        "Customer name for the reply (optional)",
        max_chars=80,
        key="ticket_customer",
        persist_state="session",
    )
    submitted = st.form_submit_button(
        "Analyse ticket", type="primary", key="analyse_ticket"
    )

if submitted:
    problem = validate_ticket(description)

    if problem:
        st.session_state.ticket_result = None
        st.warning(problem)
    else:
        engine = get_engine()
        ticket = {
            "description": description.strip(),
            "customer_name": customer_name,
        }

        try:
            with st.spinner("Analysing the ticket..."):
                result = engine.analyse_ticket(ticket)
                report = generate_incident_report(
                    ticket,
                    result["classification"],
                    result["recommendations"],
                    result["escalation"],
                    result["suggested_response"],
                )
        except Exception:
            logging.exception("Ticket analysis failed")
            st.session_state.ticket_result = None
            st.error("The ticket could not be analysed. The terminal has the details.")
        else:
            st.session_state.ticket_result = {**result, "report": report}
            add_history("Ticket", report, report["priority"], description)

result = st.session_state.ticket_result

if result:
    classification = result["classification"]
    report = result["report"]

    st.subheader("Classification")
    with st.container(horizontal=True):
        st.metric("Category", classification["category"], border=True)
        st.metric("Priority", classification["priority"], border=True)
        st.metric("Method", classification["classification_method"], border=True)

    st.markdown(f"**Escalation:** {result['escalation']}")

    show_recommendations(result["recommendations"])
    show_response(result["suggested_response"], report["report_id"])

    st.subheader("Incident report")
    download_json("Download incident report (JSON)", report, "download_ticket_report")
    with st.expander("View the report data"):
        st.json(report)
