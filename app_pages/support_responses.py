import streamlit as st

from modules.dashboard import analyse_ticket, show_response, ticket_form

st.markdown(
    "Draft a response for a ticket, or open a draft from an earlier analysis in "
    "this session."
)

submitted, description, customer_name = ticket_form("response", "Draft response")

if submitted:
    result = analyse_ticket(description, customer_name)

    if result:
        # Set before the list below is drawn, so the new draft is selected.
        st.session_state.response_choice = result["report"]["report_id"]

drafts = {
    item["report_id"]: item
    for item in st.session_state.history[::-1]
    if item["report"].get("suggested_response")
}

if not drafts:
    st.info("There are no drafts in this session yet.")
    st.stop()

choice = st.selectbox(
    "Draft to open",
    list(drafts),
    format_func=lambda key: f"{key}: {drafts[key]['summary']}",
    key="response_choice",
)

report = drafts[choice]["report"]
show_response(report["suggested_response"], report)
