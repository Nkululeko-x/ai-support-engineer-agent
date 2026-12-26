"""Correlate a support ticket with its related logs.

Correlations are possible relationships for an engineer to check, not proof of a
root cause.
"""

import re

from modules.incident_report import generate_consolidated_report
from modules.log_analyser import SEVERITY_BY_LEVEL, LogAnalyser
from modules.masking import mask_sensitive
from modules.recommendations import ESCALATION_GUIDANCE
from modules.response_generator import generate_response
from modules.utils import SIGN_IN, highest_severity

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

# Each theme pairs words customers use with words that appear in logs. Only whole
# words match, so the endings that count are written out.
THEMES = (
    (
        "Internet or WAN connection",
        r"internet|offline|connections?|connectivity|disconnect\w*",
        r"routers?|wan|links?|(?<!payment )(?<!api )gateways?|connection (?:failed|lost|dropped)"
        r"|isp|fibre|fiber|ont",
    ),
    (
        "Network outage",
        r"outages?|no internet|no service|(?:service|internet) (?:is )?down|offline"
        r"|multiple customers",
        r"outages?|unreachable|(?:networks?|links?|sites?|interfaces?)\d*\b.{0,200}\bdown",
    ),
    (
        "Slow network or packet loss",
        r"slow\w*|lag|lags|laggy|lagging|latency|buffer\w*|intermittent\w*"
        r"|packet loss|unstable|pings?",
        r"latency|packet loss|congest\w*|jitter|degraded",
    ),
    (
        "Name resolution",
        r"dns|websites?|web pages?",
        r"dns|name resolution|nxdomain|could not resolve",
    ),
    (
        "Sign-in",
        rf"{SIGN_IN}|passwords?|locked out|credentials?",
        r"auth(?:n|z|d|service|server|provider)?|oauth|authenticat\w*|(?:un)?authori[sz]\w*|credentials?"
        rf"|{SIGN_IN}"
        r"|passwords?|radius|ldap|401(?!\d)|403(?!\d)",
    ),
    (
        "VPN",
        r"vpns?",
        r"vpns?|tunnels?|ipsec",
    ),
    (
        "Portal or application",
        r"portals?|apps?|applications?|websites?|error messages?|crash\w*",
        r"database\w*|\w{0,60}exceptions?|50[0-4](?!\d)|crash\w*|connection pool"
        r"|applications?",
    ),
    (
        "Certificate",
        r"certificates?|not private|not secure",
        r"certificates?|ssl\w*|tls\w*",
    ),
    (
        "Payment",
        r"payments?|paid|charged|billed"
        # Not a SIM, network or memory card.
        r"|(?<!sim[ -])(?<!sd[ -])(?<!network )(?<!memory )(?<!interface )(?<!wi-fi )"
        r"(?<!wifi )(?<!wireless )(?<!graphics )(?<!sound )(?<!video )(?<!line )"
        r"(?<!access )(?<!id )(?<!business )cards?",
        r"payment\w*|transactions?|gateway declined",
    ),
    (
        "Activation",
        r"(?:de|re)?activat\w*|provision\w*|new installation",
        r"(?:de|re)?activat\w*|(?:de)?provision\w*",
    ),
)


def _whole_words(pattern):
    # Unlike \b, this allows names such as "auth_service" and "router01".
    return re.compile(rf"(?<![^\W_])(?:{pattern})(?![^\W\d_])", re.I)


COMPILED_THEMES = [
    (name, _whole_words(ticket), _whole_words(log)) for name, ticket, log in THEMES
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
            # An order for checking, not a measure of how probable the link is.
            "follow_up": "Check next" if severity == "Medium" else "Check first",
            "severity": severity,
            "ticket_terms": ticket_terms,
            "log_events": [item["pattern"] for item in events],
            "event_count": sum(item["count"] for item in events),
        })

    connections.sort(key=lambda item: item["follow_up"] != "Check first")
    return connections


# The start of an event describes it. Longer text only makes the search slow.
MAX_EVENT_QUERY = 1000


def _merge_recommendations(knowledge_base, ticket_matches, patterns, limit=5):
    """Add guidance for the main log events to the ticket's own matches."""

    merged = {
        (item["source"], item["title"]): {**item, "matched_on": "Ticket"}
        for item in ticket_matches
    }

    for pattern in patterns[:5]:
        for item in knowledge_base.search(
            pattern["example"][:MAX_EVENT_QUERY], limit=1
        ):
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

    # Masked first, because connections quote words from the ticket.
    description = mask_sensitive(str(ticket.get("description") or ""))
    ticket_result = engine.analyse_ticket(ticket)
    classification = ticket_result["classification"]
    logs = LogAnalyser().analyse_logs(log_lines)
    correlation = correlate(classification, description, logs)

    # The customer response follows the ticket and the serious log events that
    # share a topic with it. Unconnected events must not change what we tell the
    # customer.
    serious = [
        item for item in correlation["connections"]
        if item["follow_up"] == "Check first"
    ]
    response_priority = highest_severity(
        classification["priority"], *(item["severity"] for item in serious)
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
            related_log_events=bool(serious),
        ),
    )
