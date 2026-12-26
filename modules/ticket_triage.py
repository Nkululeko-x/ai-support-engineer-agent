import re

from modules.utils import SIGN_IN, drop_denied_outage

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
        "unable to connect",
        "service down",
        "service is down",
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
    rf"|\b{_NETWORK} (?:is|has been|has gone|went)(?: completely| still)? out\b(?! of (?!order))"
    r"|\b(?:whole|entire|our|my|the) (?:office|business|company|shop|school|store"
    r"|house|home|branch) (?:is|has been|went)(?: completely| still)? (?:offline"
    # Not "down 20% this month" or "down the road".
    r"|down\b(?=\W*$|[.,;!?]| (?:and|since|again|now|right now|today|this morning"
    r"|because of (?:the |an |your )?(?:outage|network|internet|connection))\b)"
    r"|without (?:internet|service))"
    rf"|\b{_CANNOT} (?:get online|(?:connect to|access|get onto) (?:the |my |our )?"
    r"(?:internet|network|web)\b(?! ?(?:portal|site|page|app|drive|folder|printer"
    r"|banking)))"
    r"|\b(?:no|without|lost) (?:any |all |my |our |the )?"
    r"(?:internet|service|connectivity|connection)\b"
    r"(?! (?:between|with (?:that|this|the) (?:company|person|business))\b)"
    r"(?! to (?:the |my |our )?(?:vpn|portal|app|server|printer|database))"
    r"(?! (?:issues?|problems?|interruptions?|desk|cent(?:er|re)|provider|banking"
    r"|passwords?|documents?|fees?|charges?|bills?|contract|agreement"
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
_OUTAGE = r"\boutages?\b"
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

# Fixed according to the customer. This counts only when the rest of the ticket is
# a greeting or thanks, because anything else can describe a fault that is not over.
RESOLVED = re.compile(
    r"\b(?:outage|issue|problem|fault|internet|service|connection|everything|it)"
    r" (?:is|was|has been|has now been|is now|got)(?: all| now)?"
    r" (?:resolved|fixed|restored|sorted|working again|back to normal|back up)\b"
)
COURTESY = re.compile(
    r"(?:\b(?:hi|hello|good|great|news|day|morning|afternoon|team|the|this|that|my|our"
    r"|and|so|now|already|all|today|again|thanks|thank|you|very|much|many|for|your"
    r"|quick|help|support|assistance|please|close|ticket|case)\b|[\s.,!;:-])*"
)

CATEGORY_PHRASES = {
    "Connectivity": [_LOST, _UNRELIABLE],
    "App/Portal": [rf"\b{SIGN_IN}\b"],
}

# These words count only when no other word for the category was found, so that
# "my internet is down and I want my bill refunded" stays a connectivity fault.
WEAK_PATTERNS = {
    "Billing": re.compile(r"\b(?:bills?|charges?|over-?charg(?:e|ed|ing))\b"),
}
# "Charge" also describes batteries, and these phrases are not about an invoice.
NOT_A_CHARGE = re.compile(
    r"\b(?:hold(?:s|ing)?|los(?:e|es|ing)|keep(?:s|ing)?)(?: a| any| its)? charge\b"
    r"|\bfree[ -]of[ -]charge\b|\bin charge\b|(?:n't|\bnot|\bto) charge\b"
)
PRIORITY_PHRASES = {
    "Critical": [_WIDESPREAD],
    "High": [_LOST, rf"{_NOT_URGENT}.*{_OUTAGE}"],
    "Medium": [
        _UNRELIABLE,
        r"\bwi-?fi (?:is |has been |has )?(?:down|out(?! of)|not working|stopped working)\b",
    ],
}


def _compile(keywords, phrases=(), endings="s|d|ed|ing|ion|ions"):
    # Whole words with common endings, so "ont" does not match "month".
    return [
        re.compile(rf"\b{re.escape(word)}(?:{endings})?\b")
        for word in keywords
    ] + [re.compile(phrase) for phrase in phrases]


CATEGORY_PATTERNS = {
    name: _compile(words, CATEGORY_PHRASES.get(name, ()))
    for name, words in CATEGORIES.items()
}
PRIORITY_PATTERNS = {
    # "Intermittently" counts here. For categories, "ly" would read "apply" as "app".
    name: _compile(words, PRIORITY_PHRASES.get(name, ()), "s|d|ed|ing|ion|ions|ly")
    for name, words in PRIORITIES.items()
}


def _find_priority(description):
    for name, patterns in PRIORITY_PATTERNS.items():
        if any(pattern.search(description) for pattern in patterns):
            return name

    return "Low"


def classify_ticket(ticket):
    """
    Classify a support ticket using keyword-based rules.
    """

    original = ticket.get("description") or ""
    description = drop_denied_outage(str(original).lower())

    category = "Other"
    best_score = 0

    for name, patterns in CATEGORY_PATTERNS.items():
        score = sum(bool(pattern.search(description)) for pattern in patterns)

        if not score and name in WEAK_PATTERNS:
            wording = NOT_A_CHARGE.sub(" ", description)
            score = int(bool(WEAK_PATTERNS[name].search(wording)))

        if score > best_score:
            category, best_score = name, score

    priority = _find_priority(description)

    if RESOLVED.search(description) and COURTESY.fullmatch(
        RESOLVED.sub(" ", description)
    ):
        priority = "Low"

    return {
        "category": category,
        "priority": priority,
        "description": original,
        "classification_method": "Rule-based"
    }
