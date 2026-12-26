"""Streamlit helpers shared by the dashboard pages."""

import json
import logging

import pandas as pd
import streamlit as st

from modules.log_analyser import LEVELS, filter_entries
from modules.utils import rows_to_csv, utc_now
from modules.validation import MAX_LOG_SIZE_MB, read_log_file

HISTORY_COLUMNS = ["time_utc", "type", "report_id", "severity", "summary"]
ENTRY_COLUMNS = ["line_number", "timestamp", "level", "level_source", "message"]
PROBLEM_LEVELS = ("critical", "error", "warning")


@st.cache_resource(show_spinner="Loading the knowledge base. The first load is slow.")
def load_engine():
    # Imported here so that pages without search open quickly.
    from modules.recommendations import RecommendationEngine

    engine = RecommendationEngine()
    engine.knowledge_base.load_documents()
    return engine


def get_engine():
    """Return the recommendation engine, or explain the problem and stop."""

    try:
        return load_engine()
    except Exception:
        logging.exception("Could not load the knowledge base")
        st.error(
            "The first run needs an internet connection to download the "
            "language model. Check the terminal for the full error, then reload "
            "this page.",
            title="The knowledge base could not be loaded",
        )
        st.stop()


def add_history(kind, report, severity, summary):
    st.session_state.history.append({
        "time_utc": utc_now().strftime("%Y-%m-%d %H:%M:%S"),
        "type": kind,
        "report_id": report["report_id"],
        "severity": severity,
        "summary": " ".join(summary.split())[:120],
        "report": report,
    })


def upload_log(key):
    """Show a log uploader and return (file, lines), or (None, None)."""

    uploaded = st.file_uploader(
        "Log file (.txt or .log)",
        type=["txt", "log"],
        key=key,
        max_upload_size=MAX_LOG_SIZE_MB,
    )

    if uploaded is None:
        return None, None

    try:
        return uploaded, read_log_file(uploaded.getvalue())
    except ValueError as error:
        st.error(str(error), title="This file can't be analysed")
        return None, None


def download_json(label, report, key):
    st.download_button(
        label,
        data=json.dumps(report, indent=4, ensure_ascii=False),
        file_name=f"{report['report_id']}.json",
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        key=key,
    )


def download_csv(label, rows, columns, file_name, key):
    # The byte order mark lets Excel read accented characters correctly.
    st.download_button(
        label,
        data=rows_to_csv(rows, columns).encode("utf-8-sig"),
        file_name=file_name,
        mime="text/csv",
        icon=":material/download:",
        on_click="ignore",
        disabled=not rows,
        key=key,
    )


def show_recommendations(recommendations):
    st.subheader("Troubleshooting recommendations")

    if not recommendations:
        st.info(
            "No guide in the knowledge base is a close match. Add more detail "
            "to the description, or investigate manually."
        )
        return

    st.caption(
        "Similarity compares meaning, and 1.00 is the closest. It ranks the "
        "guides and is not a confidence percentage."
    )

    for index, item in enumerate(recommendations):
        with st.expander(
            f"{item['title']} (similarity {item['similarity']:.2f})",
            expanded=index == 0,
        ):
            source = f"Source: {item['source']} ({item['guide']})"
            if "matched_on" in item:
                source += f". Matched on: {item['matched_on'].lower()}"
            st.caption(source)
            st.text(item["document"])


def show_response(reply, report_id):
    st.subheader("Suggested support response")
    st.warning(
        "This response is not sent automatically. A person must check every "
        "statement and fill in the [bracketed] parts before sending it.",
        title=reply["status"],
    )

    st.text_input("Subject", value=reply["subject"], key=f"subject_{report_id}")
    body = st.text_area(
        "Edit the draft", value=reply["body"], height=360, key=f"reply_{report_id}"
    )

    st.markdown("**Text to copy.** Use the copy icon in the corner of the box.")
    st.code(body, language=None, wrap_lines=True)

    if reply["source"]:
        st.caption(f"Based on {reply['source']}")


def show_log_counts(report):
    with st.container(horizontal=True):
        st.metric("Overall severity", report["severity"], border=True)
        st.metric("Log entries", report["total_logs"], border=True)
        st.metric("Critical", report["critical_count"], border=True)
        st.metric("Errors", report["error_count"], border=True)
        st.metric("Warnings", report["warning_count"], border=True)

    notes = [report["severity_reason"], f"{report['info_count']} informational."]
    if report["unclassified_count"]:
        notes.append(
            f"{report['unclassified_count']} without a recognisable level."
        )
    st.caption(" ".join(notes))


def show_patterns(patterns):
    st.subheader("Recurring events and failure patterns")

    if not patterns:
        st.success("No warnings, errors or critical events were found.")
        return

    st.dataframe(
        pd.DataFrame(patterns)[
            ["level", "pattern", "count", "first_seen", "last_seen"]
        ],
        column_config={
            "level": "Level",
            "pattern": st.column_config.TextColumn("Event", width="large"),
            "count": "Times seen",
            "first_seen": "First seen",
            "last_seen": "Last seen",
        },
        hide_index=True,
        alt="Warning, error and critical events grouped by message",
    )


def show_suggestions(suggestions):
    st.subheader("Suggested fixes for the detected events")

    if not suggestions:
        st.info("There are no events that need a fix.")
        return

    for item in suggestions:
        with st.container(border=True):
            st.markdown(f"**{item['area']}** ({item['level']})")
            st.caption(f"Possible failure type: {item['failure_type'].lower()}")
            st.text("Seen in the log: " + "; ".join(item["evidence"]))
            st.markdown("\n".join(f"- {action}" for action in item["actions"]))


def show_entries(report, key):
    st.subheader("Log entries")

    levels = st.pills(
        "Show levels",
        LEVELS,
        default=PROBLEM_LEVELS,
        selection_mode="multi",
        format_func=str.capitalize,
        key=f"{key}_levels",
    )
    entries = filter_entries(report["entries"], levels)

    if entries:
        st.dataframe(
            pd.DataFrame(entries)[ENTRY_COLUMNS],
            column_config={
                "line_number": st.column_config.NumberColumn("Line", width="small"),
                "timestamp": "Time",
                "level": "Level",
                "level_source": st.column_config.TextColumn(
                    "Level found by",
                    help=(
                        "Explicit: written in the log. Inferred: guessed from "
                        "the wording of the entry."
                    ),
                ),
                "message": st.column_config.TextColumn("Message", width="large"),
            },
            hide_index=True,
            alt="Log entries for the selected levels",
        )
    else:
        st.info("No entries match the selected levels.")

    return entries
