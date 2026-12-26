import re

# When two categories match equally well, the one listed first wins.
CATEGORIES = {
    "Connectivity": [
        "no internet",
        "offline",
        "connection",
        "connectivity",
        "disconnect",
        "packet loss",
        "latency",
        "slow internet",
        "outage",
        "service down",
    ],
    "Billing": [
        "invoice",
        "billing",
        "billed",
        "payment",
        "charged",
        "refund",
        "debit order",
    ],
    "Provisioning": [
        "activation",
        "provisioning",
        "not activated",
        "activate",
        "new installation",
        "package upgrade",
    ],
    "App/Portal": [
        "portal",
        "login",
        "log in",
        "password",
        "application",
        "app",
        "website",
    ],
    "Hardware/Router": [
        "router",
        "ont",
        "modem",
        "device",
        "wifi",
        "wi-fi",
        "fibre box",
    ],
}

PRIORITIES = {
    "Critical": [
        "major outage",
        "complete outage",
        "widespread outage",
        "network-wide outage",
        "entire area offline",
        "entire area is offline",
        "total service outage",
    ],
    "High": [
        "multiple customers",
        "several customers",
        "no internet",
        "no service",
        "unable to connect",
        "service down",
        "service is down",
        "cannot access the internet",
        "completely offline",
    ],
    "Medium": [
        "intermittent",
        "slow",
        "degraded",
        "frequently disconnects",
        "frequent disconnection",
        "keeps disconnecting",
        "unstable connection",
        "packet loss",
        "high latency",
    ],
}


def _compile(keywords):
    # Whole words with common endings, so "ont" does not match "month".
    return [
        re.compile(rf"\b{re.escape(word)}(?:s|d|ed|ing|ion|ions|ly)?\b")
        for word in keywords
    ]


CATEGORY_PATTERNS = {name: _compile(words) for name, words in CATEGORIES.items()}
PRIORITY_PATTERNS = {name: _compile(words) for name, words in PRIORITIES.items()}


def classify_ticket(ticket):
    """
    Classify a support ticket using keyword-based rules.
    """

    original = ticket.get("description") or ""
    description = " ".join(str(original).lower().split())

    category = "Other"
    best_score = 0

    for name, patterns in CATEGORY_PATTERNS.items():
        score = sum(bool(pattern.search(description)) for pattern in patterns)

        if score > best_score:
            category, best_score = name, score

    priority = "Low"

    for name, patterns in PRIORITY_PATTERNS.items():
        if any(pattern.search(description) for pattern in patterns):
            priority = name
            break

    return {
        "category": category,
        "priority": priority,
        "description": original,
        "classification_method": "Rule-based"
    }
