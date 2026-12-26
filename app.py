import streamlit as st

st.session_state.setdefault("history", [])
st.session_state.setdefault("ai_replies", {})
st.session_state.setdefault("ticket_result", None)
st.session_state.setdefault("log_result", None)
st.session_state.setdefault("combined_result", None)
st.session_state.setdefault("search_result", None)

page = st.navigation(
    [
        st.Page(
            "app_pages/overview.py",
            title="Overview",
            icon=":material/dashboard:",
            help="Totals and history for the analyses in this session.",
            default=True,
        ),
        st.Page(
            "app_pages/ticket_analysis.py",
            title="Ticket analysis",
            icon=":material/confirmation_number:",
            help="Classify a ticket, find guidance and draft a reply.",
        ),
        st.Page(
            "app_pages/log_analysis.py",
            title="Log analysis",
            icon=":material/article:",
            help="Find errors, recurring failures and suggested fixes in a log file.",
        ),
        st.Page(
            "app_pages/combined_analysis.py",
            title="Combined analysis",
            icon=":material/hub:",
            help="Analyse a ticket with its related logs and build one report.",
        ),
        st.Page(
            "app_pages/knowledge_base.py",
            title="Knowledge base",
            icon=":material/menu_book:",
            help="Search the troubleshooting guides by meaning.",
        ),
        st.Page(
            "app_pages/support_responses.py",
            title="Support responses",
            icon=":material/chat:",
            help="Draft a response, or open a draft from this session.",
        ),
        st.Page(
            "app_pages/incident_reports.py",
            title="Incident reports",
            icon=":material/summarize:",
            help="View, filter and download the reports from this session.",
        ),
    ],
    position="top",
)

st.set_page_config(
    page_title=f"{page.title} - AI Support Engineer Agent",
    page_icon=":material/support_agent:",
    layout="wide",
)

st.title(page.title, icon=page.icon)

page.run()

st.divider()
st.caption(
    "AI Support Engineer Agent. Portfolio prototype that runs on this computer. "
    "A ticket leaves it only if you add an API key and ask for an AI reply. "
    "Use synthetic data only."
)
