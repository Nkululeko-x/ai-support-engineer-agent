"""Correlate a support ticket with its related logs.

Correlations are possible relationships for an engineer to check, not proof of a
root cause.
"""

import re

from modules.incident_report import generate_consolidated_report
from modules.log_analyser import SEVERITY_BY_LEVEL, LogAnalyser
from modules.recommendations import ESCALATION_GUIDANCE
from modules.response_generator import generate_response
from modules.utils import highest_severity

MAX_FINDINGS = 5
MAX_TOPICS = 3

# What to investigate for each problem area in modules/log_suggestions.py.
INVESTIGATION_TOPICS = {
    "Network outage": "the network outage",
    "DNS resolution": "name resolution",
    "Database connection": "database availability",
    "Authentication": "the authentication service",
    "Certificate or TLS": "certificate validity",
    "Storage": "storage capacity",
    "Memory or CPU": "memory and CPU use",
    "Optical signal": "the optical signal",
    "Router or WAN connection": "router connectivity",
    "Latency or packet loss": "network performance",
    "Timeout": "slow upstream services",
    "Service failure": "the failing service",
}

ESCALATION_ADVICE = {
    "Critical": "Escalate immediately.",
    "High": "Escalate if the issue persists or affects multiple customers.",
    "Medium": "Escalate if the issue persists or gets worse.",
    "Low": "Escalation is not needed at this stage.",
}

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


def _build_findings(classification, patterns, connections):
    """Describe the log evidence and whether it fits the ticket."""

    findings = [
        f"Repeated {item['level']}: \"{item['pattern']}\" ({item['count']} times)."
        if item["count"] > 1
        else f"Single {item['level']}: \"{item['pattern']}\"."
        for item in patterns[:MAX_FINDINGS]
    ]

    if len(patterns) > MAX_FINDINGS:
        findings.append(
            f"{len(patterns) - MAX_FINDINGS} more events are listed in the log analysis."
        )

    if connections:
        category = classification["category"]
        subject = "Ticket" if category == "Other" else category
        findings.append(
            f"{subject} symptoms are consistent with the log evidence. This is a "
            "possible relationship. The root cause has not been proven."
        )
    else:
        findings.append(
            "No relationship was found between the ticket and the log events."
        )

    return findings


def _recommend_action(severity, suggestions, connections):
    """Say what to investigate first and when to escalate."""

    related = {event for item in connections for event in item["log_events"]}
    # Critical events are always included, because they set the severity.
    topics = [
        INVESTIGATION_TOPICS.get(item["area"], "the unrecognised log events")
        for item in suggestions
        if not related
        or item["level"] == "critical"
        or related.intersection(item["evidence"])
    ][:MAX_TOPICS]

    if not topics:
        action = "Follow the troubleshooting recommendations for the ticket."
    elif len(topics) == 1:
        action = f"Investigate {topics[0]}."
    else:
        action = f"Investigate {', '.join(topics[:-1])} and {topics[-1]}."

    if not connections:
        action = "Check that the log covers the right system and time. " + action

    return f"{action} {ESCALATION_ADVICE[severity]}"


def correlate(classification, description, logs):
    """Compare a classified ticket with a log analysis.

    The result lists possible relationships. It never states a root cause.
    """

    connections = find_connections(description, logs["patterns"])
    priority = classification["priority"]
    severity = highest_severity(priority, logs["severity"])

    severity_reason = (
        f"Highest of ticket priority ({priority}) and "
        f"log severity ({logs['severity']})."
    )
    if not connections and severity != priority:
        severity_reason += (
            " The log events may be unrelated to this ticket, so confirm the "
            "severity before escalating."
        )

    return {
        "severity": severity,
        "severity_reason": severity_reason,
        "findings": _build_findings(classification, logs["patterns"], connections),
        "connections": connections,
        "recommended_action": _recommend_action(
            severity, logs["suggestions"], connections
        ),
    }


def analyse_incident(engine, ticket, log_lines):
    """Return one consolidated incident report for a ticket and its logs."""

    description = str(ticket.get("description") or "")
    ticket_result = engine.analyse_ticket(ticket)
    classification = ticket_result["classification"]
    logs = LogAnalyser().analyse_logs(log_lines)
    correlation = correlate(classification, description, logs)

    # The customer response follows the ticket and the log events that are
    # likely to be connected to it. Unconnected events must not change what we
    # tell the customer.
    likely = [
        item for item in correlation["connections"] if item["strength"] == "Likely"
    ]
    response_priority = highest_severity(
        classification["priority"], *(item["severity"] for item in likely)
    )

    return generate_consolidated_report(
        description,
        classification,
        logs,
        correlation,
        _merge_recommendations(
            engine.knowledge_base,
            ticket_result["recommendations"],
            logs["patterns"],
        ),
        ESCALATION_GUIDANCE[correlation["severity"]],
        generate_response(
            description,
            {**classification, "priority": response_priority},
            ticket_result["recommendations"],
            str(ticket.get("customer_name") or ""),
            related_log_events=bool(likely),
        ),
    )
