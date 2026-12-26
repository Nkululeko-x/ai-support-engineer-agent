"""Streamlit helpers shared by the dashboard pages."""

import json
import logging

import pandas as pd
import streamlit as st

from modules.ai_response import (
    MAX_AI_REQUESTS,
    MODEL,
    TYPICAL_COST,
    ReplyError,
    find_api_key,
    write_wording,
)
from modules.incident_report import generate_incident_report
from modules.log_analyser import LEVELS, filter_entries
from modules.masking import mask_draft, mask_sensitive, remove_invisible
from modules.response_generator import TEMPLATE_AUTHOR, generate_response
from modules.utils import SEVERITY_ORDER, rows_to_csv, safe_rows, utc_now
from modules.validation import (
    MAX_LOG_SIZE_MB,
    MAX_TICKET_LENGTH,
    read_log_file,
    validate_ticket,
)

HISTORY_COLUMNS = ["time_utc", "type", "report_id", "severity", "summary"]
ENTRY_COLUMNS = ["line_number", "timestamp", "level", "level_source", "message"]
PROBLEM_LEVELS = ("critical", "error", "warning")

# Longer logs are kept in the history without their entries, to save memory.
MAX_HISTORY_ENTRIES = 1000
# Other lists and texts are shortened too when a report is still this long.
MAX_HISTORY_REPORT = 1_000_000
MAX_HISTORY_LIST = 100
MAX_HISTORY_TEXT = 1000
# The oldest analyses are dropped after this many.
MAX_HISTORY_ITEMS = 100
ENTRY_KEYS = ("entries", "critical_logs", "error_logs", "warning_logs")


@st.cache_resource(show_spinner="Loading the knowledge base. The first load is slow.")
def load_engine():
    # Imported here so that pages without search open quickly.
    from modules.recommendations import RecommendationEngine

    engine = RecommendationEngine()
    engine.knowledge_base.load_documents()
    return engine


def load_guides():
    """Return all guide sections, or explain the problem and return None."""

    from modules.knowledge_base import KnowledgeBaseError, read_guides

    try:
        return read_guides()
    except KnowledgeBaseError as error:
        st.error(str(error), title="The guides could not be read")
    except OSError:
        logging.exception("Could not read the guides")
        st.error(
            "Check that the files in data/knowledge_base can be opened. The "
            "terminal has the details.",
            title="The guides could not be read",
        )

    return None


def get_engine():
    """Return the recommendation engine, or explain the problem and stop."""

    from modules.knowledge_base import KnowledgeBaseError

    try:
        engine = load_engine()
    except KnowledgeBaseError as error:
        st.error(str(error), title="The knowledge base could not be loaded")
        st.stop()
    except Exception:
        logging.exception("Could not load the knowledge base")
        st.error(
            "If this is the first run, check your internet connection, because "
            "the language model has to be downloaded once. Otherwise, close the "
            "dashboard, delete the folder data/chroma_db and start again. The "
            "folder is rebuilt from the guides. The terminal has the full error.",
            title="The knowledge base could not be loaded",
        )
        st.stop()

    if not engine.knowledge_base.section_count:
        st.warning(
            "No troubleshooting guides were found in data/knowledge_base, so "
            "searches return nothing. Restore the files and restart the dashboard."
        )

    return engine


def clean_text(text, source):
    """Remove invisible characters, and tell the user if there were any."""

    text, removed = remove_invisible(text)

    if removed:
        st.warning(
            f"Invisible characters removed from {source}: {removed:,}. They are often "
            "harmless, but they can hide instructions that an AI tool would read. "
            "Check where the text came from.",
            title="Hidden text removed",
        )

    return text


def ticket_form(prefix, button_label):
    """Show the ticket inputs and return (submitted, description, name)."""

    with st.form(f"{prefix}_form"):
        description = st.text_area(
            "Ticket description",
            placeholder=(
                "Example: Customer reports intermittent internet connection and "
                "frequent disconnections."
            ),
            height=150,
            max_chars=MAX_TICKET_LENGTH,
            key=f"{prefix}_description",
            persist_state="session",
        )
        customer_name = st.text_input(
            "Customer name for the response (optional)",
            max_chars=80,
            key=f"{prefix}_customer",
            persist_state="session",
        )
        submitted = st.form_submit_button(
            button_label, type="primary", key=f"analyse_{prefix}"
        )

    return (
        submitted,
        clean_text(description, "the ticket"),
        clean_text(customer_name, "the customer name"),
    )


def analyse_ticket(description, customer_name):
    """Analyse a ticket, record it, and return the result or None."""

    problem = validate_ticket(description)

    if problem:
        st.warning(problem)
        return None

    engine = get_engine()
    ticket = {"description": description.strip(), "customer_name": customer_name}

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
        st.error("The ticket could not be analysed. The terminal has the details.")
        return None

    add_history("Ticket", report, report["priority"], description)
    return {**result, "report": report}


def filter_history(key):
    """Show a severity filter and return matching history, newest first."""

    severities = st.pills(
        "Show severities",
        SEVERITY_ORDER[::-1],
        default=SEVERITY_ORDER,
        selection_mode="multi",
        key=key,
    )
    return [
        item for item in st.session_state.history[::-1]
        if item["severity"] in severities
    ]


def show_history(items):
    st.dataframe(
        pd.DataFrame(safe_rows(items, HISTORY_COLUMNS)),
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


def _shorten(value):
    """Shorten the long lists and texts in part of a report."""

    if isinstance(value, dict):
        return {key: _shorten(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shorten(item) for item in value[:MAX_HISTORY_LIST]]
    if isinstance(value, str) and len(value) > MAX_HISTORY_TEXT:
        return value[:MAX_HISTORY_TEXT] + " [shortened]"
    return value


def for_history(report):
    """Return a report that is small enough to keep for the whole session."""

    long_log = len(report.get("entries", ())) > MAX_HISTORY_ENTRIES
    size = 0 if long_log else len(json.dumps(report))

    if not long_log and size <= MAX_HISTORY_REPORT:
        return report

    kept = {key: value for key, value in report.items() if key not in ENTRY_KEYS}
    note = "The log entries are left out because the log is long."

    if len(json.dumps(kept)) > MAX_HISTORY_REPORT:
        # The draft stays the same object, so that edits still reach this copy.
        kept = {
            key: value if key == "suggested_response" else _shorten(value)
            for key, value in kept.items()
        }
        note += " Other long lists and texts are shortened."

    return {**kept, "note": f"{note} Analyse the file again to download them."}


def clear_history():
    """Remove the history and the results that are still shown on the pages."""

    st.session_state.history = []
    st.session_state.ai_replies = {}
    for key in ("ticket_result", "log_result", "combined_result"):
        st.session_state[key] = None


def add_history(kind, report, severity, summary):
    st.session_state.history.append({
        "time_utc": utc_now().strftime("%Y-%m-%d %H:%M:%S"),
        "type": kind,
        "report_id": report["report_id"],
        "severity": severity,
        "summary": mask_sensitive(" ".join(summary.split()))[:120],
        "report": for_history(report),
    })
    del st.session_state.history[:-MAX_HISTORY_ITEMS]


def upload_log(key, on_change=None):
    """Show a log uploader and return (file, lines), or (None, None)."""

    uploaded = st.file_uploader(
        "Log file (.txt or .log)",
        type=["txt", "log"],
        key=key,
        max_upload_size=MAX_LOG_SIZE_MB,
        on_change=on_change,
    )

    if uploaded is None:
        return None, None

    try:
        lines = read_log_file(uploaded.getvalue())
    except ValueError as error:
        st.error(str(error), title="This file can't be analysed")
        return None, None

    return uploaded, clean_text("\n".join(lines), "the log").split("\n")


def download_json(label, report, key):
    st.download_button(
        label,
        data=json.dumps(mask_draft(report), indent=4, ensure_ascii=False),
        file_name=f"{report['report_id']}.json",
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        key=key,
    )


def download_reports(label, items, file_name, key):
    """Offer several reports as one file, built only when it is downloaded."""

    st.download_button(
        label,
        data=lambda: json.dumps(
            [mask_draft(item["report"]) for item in items],
            indent=4,
            ensure_ascii=False,
        ),
        file_name=file_name,
        mime="application/json",
        icon=":material/download:",
        on_click="ignore",
        disabled=not items,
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


def write_ai_body(reply, report, api_key):
    """Return the draft with AI wording, or raise ReplyError.

    Only the text of the reply changes. The model has no way to change the category,
    the priority or the status, or to send anything.
    """

    ticket = report.get("ticket", report)
    description = report.get("incident_description") or ticket.get("description", "")
    section = None

    if reply["source"]:
        section = next(
            (
                item for item in load_guides() or ()
                if (item["title"], item["source"]) == (reply["guide"], reply["source"])
            ),
            None,
        )
        if section is None:
            raise ReplyError("The guide for this draft was not found.")

    wording = write_wording(
        description,
        ticket["category"],
        section["document"] if section else "",
        api_key,
    )
    return generate_response(
        description,
        {"category": ticket["category"], "priority": reply["priority"]},
        [section] if section else [],
        reply["customer_name"],
        related_log_events=any(
            item["follow_up"] == "Check first"
            for item in report.get("connections", ())
        ),
        wording=wording,
    )["body"]


def reply_box_key(report_id, version):
    """Each version has its own text box, so that a new one shows its own text."""

    return f"reply_{report_id}_{version}"


def show_ai_option(reply, report):
    """Offer AI wording if there is an API key. Return the number of the version shown.

    Every AI reply is a new version of the draft. The earlier ones stay available with
    their edits, so nothing that a person typed is lost.
    """

    report_id = report["report_id"]
    state = st.session_state.ai_replies.setdefault(report_id, {
        "shown": 0,
        "requests": 0,
        "versions": [{"body": reply["body"], "written_by": reply["written_by"]}],
    })
    versions = state["versions"]
    api_key = find_api_key()

    # Save edits first. One can be made in the same moment as a press of a button
    # below, or in the earlier version while a new one is on its way.
    for number, version in enumerate(versions):
        version["body"] = remove_invisible(st.session_state.get(
            reply_box_key(report_id, number), version["body"]
        ))[0]

    if api_key:
        with st.container(border=True):
            st.markdown("**Optional: word this draft with AI**")
            st.caption(
                "This sends the ticket text to Anthropic, an outside service, with "
                "the possible causes and customer steps from the guide. The log and "
                "the customer name field are not sent. Common formats of passwords, "
                "keys and email addresses are hidden first, but names, phone, ID, "
                "card and account numbers in the ticket are not. Use made-up tickets "
                f"only. Each reply costs an estimated {TYPICAL_COST}, charged to your "
                "Anthropic account."
            )
            full = state["requests"] >= MAX_AI_REQUESTS

            if st.button(
                "Send ticket and write with AI", key=f"ai_{report_id}", disabled=full
            ) and not full:
                # Counted even if it fails, because it can still cost money.
                state["requests"] += 1
                try:
                    with st.spinner("Waiting for the AI reply..."):
                        body = write_ai_body(reply, report, api_key)
                        # Saved before any other call to Streamlit. If the user did
                        # something while waiting, Streamlit stops this run there,
                        # and a reply that was paid for would be lost.
                        versions.append({
                            "body": body, "written_by": f"AI ({MODEL}) and template"
                        })
                        state["shown"] = len(versions) - 1
                except ReplyError as error:
                    st.warning(f"{error} The draft below has not changed.")
                except Exception:
                    logging.exception("The AI reply failed")
                    st.warning(
                        "The AI reply failed, so the draft below has not changed. "
                        "The terminal has the details."
                    )
                else:
                    st.rerun()
            if full:
                st.caption(f"The limit of {MAX_AI_REQUESTS} AI requests for a draft is reached.")

    if len(versions) > 1:
        state["shown"] = st.selectbox(
            "Version of the draft",
            range(len(versions)),
            index=state["shown"],
            format_func=lambda number: (
                f"{number + 1}: {'AI' if number else 'Template'}"
            ),
            help="Each version keeps your edits. The report uses the one shown here.",
            # A new version resets the choice to the newest one.
            key=f"version_{report_id}_{len(versions)}",
        )

    reply.update(versions[state["shown"]])

    if reply["written_by"] != TEMPLATE_AUTHOR:
        st.info(
            "An AI model wrote the opening and the explanation, and chose which "
            "steps of the guide to include. It can be wrong, or be misled by text in "
            "the ticket. Check it against the ticket and the guide."
        )

    return state["shown"]


def show_response(reply, report):
    """Show an editable draft. Edits are saved in the reply, and so in its report."""

    report_id = report["report_id"]
    st.subheader("Suggested support response")
    st.warning(
        "This response is not sent automatically. A person must check every "
        "statement and fill in the [bracketed] parts before sending it.",
        title=reply["status"],
    )

    version = show_ai_option(reply, report)

    subject = st.text_input(
        "Subject",
        value=reply["subject"],
        key=f"subject_{report_id}",
    )
    reply["subject"] = clean_text(subject, "the subject")
    body = st.text_area(
        "Edit the draft",
        value=reply["body"],
        height=360,
        key=reply_box_key(report_id, version),
    )
    reply["body"] = clean_text(body, "the draft")

    st.markdown("**Text to copy.** Use the copy icon in the corner of the box.")
    st.code(reply["body"], language=None, wrap_lines=True)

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


def show_patterns(patterns, unclassified_count=0):
    st.subheader("Recurring events and failure patterns")

    if not patterns:
        if unclassified_count:
            st.warning(
                "No warnings, errors or critical events were recognised. Entries "
                f"without a recognisable level: {unclassified_count}. Check them "
                "by hand before treating this log as healthy."
            )
        else:
            st.success("No warnings, errors or critical events were found.")
        return

    st.dataframe(
        pd.DataFrame(safe_rows(
            patterns, ["level", "pattern", "count", "first_seen", "last_seen"]
        )),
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
        st.info("There are no recognised events to suggest a fix for.")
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
            pd.DataFrame(safe_rows(entries, ENTRY_COLUMNS)),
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
