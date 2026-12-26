import streamlit as st

from modules.dashboard import (
    analyse_ticket,
    download_json,
    show_recommendations,
    show_response,
    ticket_form,
)
from modules.masking import mask_draft

submitted, description, customer_name = ticket_form("ticket", "Analyse ticket")

if submitted:
    st.session_state.ticket_result = analyse_ticket(description, customer_name)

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
        st.json(mask_draft(report))
