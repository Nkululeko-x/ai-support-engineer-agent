
import json
import streamlit as st

from modules.recommendations import RecommendationEngine
from modules.incident_report import generate_incident_report
from modules.log_analyser import LogAnalyser


st.set_page_config(
    page_title="AI Support Engineer Agent",
    page_icon="🤖",
    layout="wide"
)


@st.cache_resource
def load_engine():
    """Initialize and cache the recommendation engine."""

    engine = RecommendationEngine()
    engine.knowledge_base.load_documents()

    return engine


st.title("🤖 AI Support Engineer Agent")

st.markdown(
    """
    An intelligent support-engineering prototype combining
    ticket classification, semantic knowledge-base search,
    troubleshooting recommendations, log analysis and incident reporting.
    """
)

st.divider()

# Initialize the ticket recommendation engine

try:
    engine = load_engine()

except Exception as error:
    st.error(f"Could not initialize the support engine: {error}")
    st.stop()


# --------------------------------------------------
# SECTION 1: SUPPORT TICKET ANALYSIS
# --------------------------------------------------

st.header("1. Support Ticket Analysis")

ticket_description = st.text_area(
    "Ticket description",
    placeholder=(
        "Example: Customer reports intermittent internet "
        "connection and frequent disconnections."
    ),
    height=150
)

if st.button("Analyse Support Ticket", type="primary"):

    if not ticket_description.strip():
        st.warning("Please enter a support ticket description.")

    else:
        ticket = {
            "description": ticket_description.strip()
        }

        with st.spinner("Analysing support ticket..."):

            result = engine.analyse_ticket(ticket)

            classification = result["classification"]
            recommendations = result["recommendations"]
            escalation = result["escalation"]

            report = generate_incident_report(
                ticket,
                classification,
                recommendations,
                escalation
            )

        st.session_state["analysis_result"] = result
        st.session_state["incident_report"] = report


if "analysis_result" in st.session_state:

    result = st.session_state["analysis_result"]

    classification = result["classification"]
    recommendations = result["recommendations"]
    escalation = result["escalation"]

    st.subheader("Ticket Classification")

    col1, col2, col3 = st.columns(3)

    col1.metric("Category", classification["category"])
    col2.metric("Priority", classification["priority"])
    col3.metric(
        "Classification Method",
        classification["classification_method"]
    )

    st.subheader("Troubleshooting Recommendations")

    if recommendations:

        for index, recommendation in enumerate(
            recommendations, start=1
        ):

            with st.expander(
                f"Recommendation {index} — "
                f"Distance: {recommendation['distance']}"
            ):
                st.write(recommendation["document"])

        st.caption(
            "Lower distance generally indicates a closer semantic match."
        )

    else:
        st.info("No matching knowledge-base documents were found.")

    st.subheader("Escalation Guidance")
    st.write(escalation)

    st.subheader("Incident Report")

    report = st.session_state["incident_report"]

    st.json(report)

    report_json = json.dumps(
        report,
        indent=4,
        ensure_ascii=False
    )

    st.download_button(
        label="Download Incident Report (JSON)",
        data=report_json,
        file_name=f"{report['report_id']}.json",
        mime="application/json"
    )


# --------------------------------------------------
# SECTION 2: TECHNICAL LOG ANALYSIS
# --------------------------------------------------

st.divider()

st.header("2. Technical Log Analysis")

st.write(
    "Upload a synthetic technical log file in TXT format "
    "to identify errors, warnings, critical events and repeated failures."
)

uploaded_file = st.file_uploader(
    "Upload a log file (.txt)",
    type=["txt"],
    key="log_file"
)

if uploaded_file is not None:

    try:
        log_content = uploaded_file.getvalue().decode("utf-8")
        log_lines = log_content.splitlines()

        analyser = LogAnalyser()

        log_result = analyser.analyse_logs(log_lines)

        st.subheader("Log Analysis Results")

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Total Logs", log_result["total_logs"])
        col2.metric("Critical", log_result["critical_count"])
        col3.metric("Errors", log_result["error_count"])
        col4.metric("Warnings", log_result["warning_count"])

        st.metric(
            "Overall Severity",
            log_result["severity"]
        )

        st.write(
            f"Informational logs: {log_result['info_count']}"
        )

        st.subheader("Repeated Errors")

        if log_result["repeated_errors"]:

            for item in log_result["repeated_errors"]:

                st.warning(
                    f"{item['error']} — "
                    f"Repeated {item['count']} times"
                )

        else:
            st.success("No repeated errors detected.")

        st.subheader("Detected Critical Events")

        if log_result["critical_logs"]:

            for log in log_result["critical_logs"]:
                st.error(log)

        else:
            st.success("No critical events detected.")

        st.subheader("Detected Errors")

        if log_result["error_logs"]:

            for log in log_result["error_logs"]:
                st.warning(log)

        else:
            st.success("No errors detected.")

        log_report_json = json.dumps(
            log_result,
            indent=4,
            ensure_ascii=False
        )

        st.download_button(
            label="Download Log Analysis Report (JSON)",
            data=log_report_json,
            file_name=f"{log_result['report_id']}.json",
            mime="application/json",
            key="download_log_report"
        )

    except UnicodeDecodeError:
        st.error(
            "Could not read this file as UTF-8 text. "
            "Please upload a standard TXT log file."
        )

    except Exception as error:
        st.error(f"Log analysis failed: {error}")


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "AI Support Engineer Agent | Portfolio Prototype | "
    "Local processing with open-source components"
)
