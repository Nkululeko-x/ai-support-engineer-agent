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


# People rarely use the exact keywords above, so these patterns cover everyday
# ways to say that service is lost, unreliable or down for a whole area.
_NETWORK = r"(?:internet|broadband|connection|network|line|fibre|(?:my|our|the|their) service)"
_FILLER = (
    r"(?: (?:is|are|has|have|was|been|went|gone|completely|totally|still|now"
    r"|again|currently|just))*"
)
_CANNOT = r"(?:cannot|can not|can't|cant|unable to|not able to|could not|couldn't)"

_LOST = (
    rf"\b{_NETWORK}{_FILLER} (?:down|dead|offline|not working|stopped working"
    r"|(?:isn't|doesn't|does not|won't) work(?:ing)?)\b"
    rf"|\b{_CANNOT} (?:get online|(?:connect to|access|get onto) (?:the |my |our )?"
    r"(?:internet|network|web)\b(?! ?(?:portal|site|page|app|drive|folder|printer)))"
    r"|\b(?:no|without|lost) (?:any |all |my |our |the )?"
    r"(?:internet|service|connectivity)\b"
    r"(?! (?:passwords?|documents?|fees?|charges?|bills?|contract|agreement"
    r"|details|account|number|package|router))"
)
_UNRELIABLE = (
    rf"\b{_NETWORK} (?:(?:is|keeps|kept|has been) )?"
    r"(?:drops|dropping|dropped|cutting (?:out|off)|cuts (?:out|off)"
    r"|disconnecting|going (?:down|off|offline))\b"
)
# An outage that is planned, denied or only asked about is not an urgent fault.
_NOT_URGENT = (
    r"^(?!.*\b(?:refund|credit|compensation|planned|scheduled"
    r"|notifications?|newsletter)\b)"
)
_OUTAGE = r"(?<!\bno )(?<!\bnot an )\boutages?\b"
_AREA = r"(?:area|suburb|street|building|neighbou?rhood|town|city|region|estate)"
_MANY = (
    r"(?:(?<!\bnot )\b(?:(?:hundreds|thousands|dozens) of|all(?: of)?|every|entire"
    r"|whole)(?: the| our)? (?:customers?|clients?|users?|people|homes|households"
    rf"|{_AREA})\b|\beveryone in (?:my|our|the) {_AREA}\b)"
)
# Only a network service counts here, because "not working" for all users can
# also describe a button on a page.
_DOWN = (
    rf"(?:{_OUTAGE}|\boffline\b|\b{_NETWORK}{_FILLER} (?:down|not working)\b"
    r"|\b(?:no|without|lost) (?:internet|service|connectivity)\b)"
)
_WIDESPREAD = (
    rf"{_NOT_URGENT}.*(?:{_MANY} (?:is|are|went) down\b"
    rf"|{_MANY}[^.!?]*{_DOWN}|{_DOWN}[^.!?]*{_MANY})"
)

CATEGORY_PHRASES = {"Connectivity": [_LOST, _UNRELIABLE]}

# These words count only when no other word for the category was found, so that
# "my internet is down and I want my bill refunded" stays a connectivity fault.
# "Charge" also describes batteries, and "in charge" and "free of charge" are not
# about an amount on an invoice.
WEAK_PATTERNS = {
    "Billing": re.compile(
        r"\bbills?\b|\bover-?charg(?:e|ed|ing)\b"
        r"|(?<!n't )(?<!not )(?<!\bto )(?<!\bin )(?<!\bfree of )(?<!\bhold )"
        r"(?<!\blose )(?<!\bloses )(?<!\blosing )\bcharges?\b"
    ),
}
PRIORITY_PHRASES = {
    "Critical": [_WIDESPREAD],
    "High": [_LOST, rf"{_NOT_URGENT}.*{_OUTAGE}"],
    "Medium": [_UNRELIABLE],
}


def _compile(keywords, phrases=()):
    # Whole words with common endings, so "ont" does not match "month".
    return [
        re.compile(rf"\b{re.escape(word)}(?:s|d|ed|ing|ion|ions|ly)?\b")
        for word in keywords
    ] + [re.compile(phrase) for phrase in phrases]


CATEGORY_PATTERNS = {
    name: _compile(words, CATEGORY_PHRASES.get(name, ()))
    for name, words in CATEGORIES.items()
}
PRIORITY_PATTERNS = {
    name: _compile(words, PRIORITY_PHRASES.get(name, ()))
    for name, words in PRIORITIES.items()
}


def classify_ticket(ticket):
    """
    Classify a support ticket using keyword-based rules.
    """

    original = ticket.get("description") or ""
    description = " ".join(str(original).lower().replace("\u2019", "'").split())

    category = "Other"
    best_score = 0

    for name, patterns in CATEGORY_PATTERNS.items():
        score = sum(bool(pattern.search(description)) for pattern in patterns)

        if not score and name in WEAK_PATTERNS:
            score = int(bool(WEAK_PATTERNS[name].search(description)))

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
