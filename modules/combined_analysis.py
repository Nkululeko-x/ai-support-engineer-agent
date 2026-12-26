"""Analyse a support ticket together with its related logs."""

import re

from modules.log_analyser import SEVERITY_BY_LEVEL, LogAnalyser
from modules.recommendations import ESCALATION_GUIDANCE
from modules.response_generator import generate_response
from modules.utils import highest_severity, make_report_id, utc_now

# Each theme pairs words customers use with words that appear in logs.
THEMES = (
    (
        "Internet or WAN connection",
        r"no internet|internet|offline|connection|connectivity|disconnect\w*",
        r"router|\bwan\b|\blink\b|gateway|connection (?:failed|lost|dropped)"
        r"|\bisp\b|fibre|fiber|\bont\b",
    ),
    (
        "Network outage",
        r"outage|no internet|no service|service (?:is )?down|offline"
        r"|multiple customers",
        r"outage|unreachable|(?:network|link|site).*\bdown\b",
    ),
    (
        "Slow network or packet loss",
        r"slow|lag|latency|buffer\w*|intermittent|packet loss|unstable|ping",
        r"latency|packet loss|congestion|jitter|degraded",
    ),
    (
        "Name resolution",
        r"\bdns\b|websites?|web pages?",
        r"\bdns\b|name resolution|nxdomain|could not resolve",
    ),
    (
        "Sign-in",
        r"log ?in|sign ?in|password|locked out|credentials",
        r"auth\w*|login|credential\w*|password|radius|ldap|\b401\b|\b403\b",
    ),
    (
        "VPN",
        r"\bvpn\b",
        r"\bvpn\b|tunnel|ipsec",
    ),
    (
        "Portal or application",
        r"portal|\bapp\b|application|website|error message|crash\w*",
        r"database|exception|\b50[0-4]\b|crash\w*|connection pool|application",
    ),
    (
        "Certificate",
        r"certificate|not private|not secure",
        r"certificate|\bssl\b|\btls\b",
    ),
    (
        "Payment",
        r"payment|paid|charged|card",
        r"payment|transaction|gateway declined",
    ),
    (
        "Activation",
        r"activat\w*|provision\w*|new installation",
        r"provision\w*|activat\w*",
    ),
)

COMPILED_THEMES = [
    (name, re.compile(ticket, re.I), re.compile(log, re.I))
    for name, ticket, log in THEMES
]


def find_connections(description, patterns):
    """Find themes that appear in both the ticket and the log events."""

    connections = []

    for theme, ticket_regex, log_regex in COMPILED_THEMES:
        ticket_terms = sorted(
            {match[0].lower() for match in ticket_regex.finditer(description)}
        )
        events = [item for item in patterns if log_regex.search(item["example"])]

        if not ticket_terms or not events:
            continue

        severity = highest_severity(
            *(SEVERITY_BY_LEVEL[item["level"]] for item in events)
        )

        connections.append({
            "theme": theme,
            "strength": "Possible" if severity == "Medium" else "Likely",
            "severity": severity,
            "ticket_terms": ticket_terms,
            "log_events": [item["pattern"] for item in events],
            "event_count": sum(item["count"] for item in events),
        })

    connections.sort(key=lambda item: item["strength"] != "Likely")
    return connections


def _merge_recommendations(knowledge_base, ticket_matches, patterns, limit=5):
    """Add guidance for the main log events to the ticket's own matches."""

    merged = {
        (item["source"], item["title"]): {**item, "matched_on": "Ticket"}
        for item in ticket_matches
    }

    for pattern in patterns[:5]:
        for item in knowledge_base.search(pattern["example"], limit=1):
            key = (item["source"], item["title"])

            if key in merged:
                if merged[key]["matched_on"] == "Ticket":
                    merged[key]["matched_on"] = "Ticket and logs"
            else:
                merged[key] = {**item, "matched_on": "Logs"}

    # Guidance supported by both sources comes first.
    ranked = sorted(
        merged.values(),
        key=lambda item: (
            item["matched_on"] != "Ticket and logs", -item["similarity"]
        ),
    )
    return ranked[:limit]


def _build_findings(classification, logs, connections):
    findings = [
        f"The ticket was classified as {classification['category']} with "
        f"{classification['priority']} priority.",
        f"The logs contain {logs['critical_count']} critical, "
        f"{logs['error_count']} error and {logs['warning_count']} warning "
        f"entries out of {logs['total_logs']}.",
    ]

    findings += [
        f"\"{item['pattern']}\" occurred {item['count']} times."
        for item in logs["patterns"]
        if item["count"] > 1
    ]

    if connections:
        findings += [
            f"{item['strength']} connection: {item['theme']}. The ticket mentions "
            f"{', '.join(item['ticket_terms'])}, and the logs show "
            f"{'; '.join(item['log_events'])}."
            for item in connections
        ]
    else:
        findings.append(
            "No connection was found between the ticket and the log events. "
            "Check that the logs cover the right system and time."
        )

    return findings


def analyse_incident(engine, ticket, log_lines):
    """Return one consolidated incident report for a ticket and its logs."""

    description = str(ticket.get("description") or "")
    ticket_result = engine.analyse_ticket(ticket)
    logs = LogAnalyser().analyse_logs(log_lines)

    classification = ticket_result["classification"]
    connections = find_connections(description, logs["patterns"])
    severity = highest_severity(classification["priority"], logs["severity"])

    severity_reason = (
        f"Highest of ticket priority ({classification['priority']}) and "
        f"log severity ({logs['severity']})."
    )
    if not connections and severity != classification["priority"]:
        severity_reason += (
            " The log events may be unrelated to this ticket, so confirm the "
            "severity before escalating."
        )

    # The customer reply follows the ticket and the log events that are likely
    # to be connected to it. Unconnected events must not change what we tell
    # the customer.
    reply_priority = highest_severity(
        classification["priority"],
        *(item["severity"] for item in connections if item["strength"] == "Likely"),
    )

    return {
        "report_id": make_report_id("CIR"),
        "created_at": utc_now().isoformat(),
        "status": "Open",
        "severity": severity,
        "severity_reason": severity_reason,
        "incident_description": description,
        "category": classification["category"],
        "ticket_priority": classification["priority"],
        "log_severity": logs["severity"],
        "log_report_id": logs["report_id"],
        "log_counts": {
            "total": logs["total_logs"],
            "critical": logs["critical_count"],
            "error": logs["error_count"],
            "warning": logs["warning_count"],
        },
        "findings": _build_findings(classification, logs, connections),
        "connections": connections,
        "log_patterns": logs["patterns"],
        "recommendations": _merge_recommendations(
            engine.knowledge_base,
            ticket_result["recommendations"],
            logs["patterns"],
        ),
        "log_suggestions": logs["suggestions"],
        "escalation_guidance": ESCALATION_GUIDANCE[severity],
        "suggested_reply": generate_response(
            description,
            {**classification, "priority": reply_priority},
            ticket_result["recommendations"],
            str(ticket.get("customer_name") or ""),
            related_log_events=any(
                item["strength"] == "Likely" for item in connections
            ),
        ),
    }
