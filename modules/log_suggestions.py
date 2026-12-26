"""Rule-based troubleshooting suggestions for events found in logs."""

import re

from modules.utils import SIGN_IN

# Each rule has a problem area, a failure type, a pattern and actions.
# Order matters: an event takes the first rule that matches it.
RULES = (
    (
        "Network outage",
        "Network",
        # Bounded, because an unlimited gap is slow on very long lines.
        r"outage|(network|link|interface|site).{0,200}\bdown\b",
        [
            "Confirm which sites and customers are affected.",
            "Check network monitoring, power and recent network changes.",
            "Open a major incident if more than one customer is affected.",
        ],
    ),
    (
        "DNS resolution",
        "Network",
        r"\bdns\b|name resolution|could not resolve|nxdomain",
        [
            "Test name resolution against the configured DNS server and a second one.",
            "Check that port 53 is reachable and the DNS service is running.",
        ],
    ),
    (
        "Database connection",
        "Database",
        r"database|\bsql\b|connection pool|deadlock",
        [
            "Confirm that the database service is running and accepts connections.",
            "Compare open connections with the configured limit.",
            "Check credentials and firewall rules after recent changes.",
        ],
    ),
    (
        "Authentication",
        "Authentication",
        # Not "authority", which belongs to certificates.
        rf"auth(?!or(?!i[sz]))|\b{SIGN_IN}\b|login|credential|password|radius|ldap"
        r"|access denied|\b401\b|\b403\b",
        [
            "Check whether one account or many accounts are affected.",
            "Confirm that the authentication service is reachable.",
            "Review repeated failures from one source as a possible security event.",
        ],
    ),
    (
        "Certificate or TLS",
        "Application",
        r"certificate|\bssl\b|\btls\b|handshake",
        [
            "Check the certificate expiry date, host name and chain.",
            "Confirm that the system clock is correct.",
        ],
    ),
    (
        "Storage",
        "Infrastructure",
        r"disk|no space left|storage|volume.{0,200}full",
        [
            "Find the full volume and its largest folders.",
            "Rotate or archive old logs, then add a disk usage alert.",
        ],
    ),
    (
        "Memory or CPU",
        "Infrastructure",
        r"out of memory|\boom\b|memory|\bcpu\b",
        [
            "Check memory and CPU use around the time of the event.",
            "Look for a process that keeps growing and review recent releases.",
        ],
    ),
    (
        "Optical signal",
        "Network",
        r"\bont\b|\blos\b|optical|loss of signal|fibre|fiber",
        [
            "Check the ONT optical power and indicator lights.",
            "Check other customers on the same splitter.",
            "Book a field visit if the signal does not return.",
        ],
    ),
    (
        "Router or WAN connection",
        "Network",
        r"router|\bwan\b|gateway (unreachable|down)|connection (failed|lost|dropped)",
        [
            "Check connectivity to the router with ping and traceroute.",
            "Check the device status: power, uptime and WAN link.",
            "Review network monitoring for related alerts.",
            "Review router configuration and firmware changes.",
        ],
    ),
    (
        "Latency or packet loss",
        "Network",
        r"latency|packet loss|jitter|congestion",
        [
            "Run ping and traceroute to find where the delay or loss starts.",
            "Check link utilisation and interface error counters.",
        ],
    ),
    (
        "Timeout",
        "Application",
        r"time[d]?[ -]?out|\b504\b",
        [
            "Find which upstream service did not answer in time.",
            "Check load on that service and the network path to it.",
        ],
    ),
    (
        "Service failure",
        "Application",
        r"service|process|crash|exception|\b50[0-3]\b|connection refused",
        [
            "Check the service status and the log lines before the failure.",
            "Review recent deployments and configuration changes.",
            "Restart or roll back, then monitor the service.",
        ],
    ),
)

COMPILED_RULES = [
    (area, failure_type, re.compile(pattern, re.I), actions)
    for area, failure_type, pattern, actions in RULES
]

FALLBACK = (
    "Needs manual review",
    "Unknown",
    [
        "Read the log entries before and after this event.",
        "Search the knowledge base for the exact message.",
    ],
)


def suggest_fixes(patterns):
    """Return one suggestion per problem area, most serious first."""

    suggestions = {}

    for item in patterns:
        area, failure_type, actions = FALLBACK

        for rule_area, rule_type, regex, rule_actions in COMPILED_RULES:
            if regex.search(item["example"]):
                area, failure_type, actions = rule_area, rule_type, rule_actions
                break

        suggestion = suggestions.setdefault(area, {
            "area": area,
            "failure_type": failure_type,
            "level": item["level"],
            "actions": list(actions),
            "evidence": [],
            "event_count": 0,
        })
        suggestion["evidence"].append(item["pattern"])
        suggestion["event_count"] += item["count"]

    return list(suggestions.values())
