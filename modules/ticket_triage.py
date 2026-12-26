"""Find the category and priority of a ticket.

classify_ticket uses keywords and patterns only. combine_with_examples adds the result
of comparing the ticket with labelled examples (modules/ticket_examples.py), because
people rarely use the exact keywords.

PRIORITY_MEANINGS is the one definition of each priority. The examples, the ticket sets
in data/evaluation and the README use the same definitions.
"""

import re

from modules.utils import DENIED_OUTAGE, SIGN_IN, drop_denied_outage, highest_severity

PRIORITY_MEANINGS = {
    "Critical": (
        "Many customers have lost a service, or a system that everyone needs, such "
        "as sign-in, has stopped."
    ),
    "High": (
        "One customer, a home or a business, has no service at all, many customers "
        "have a poor service, or an internal system has stopped."
    ),
    "Medium": (
        "Something works badly or not as it should, or there is a problem with a "
        "payment, an account, an order or equipment."
    ),
    "Low": "A question, a request or a comment. Nothing is broken.",
}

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


# The checks below decide when a ticket reports nothing that is broken. They look at
# one clause at a time, so that "Hi, can you help? The whole town is offline" counts as
# a fault. A clause that no check recognises also counts as one.
_CLAUSE_END = re.compile(r"[.,;:!?\n]+|\bbut\b|\bhowever\b")
_FAULT = re.compile(
    r"\b(?:not|never|cannot|cant|broken|wrong|fail(?:s|ed|ing|ure)?|errors?|faulty"
    r"|crash(?:es|ed|ing)?|slow(?:ly|er)?|stuck|stopped|keeps|still|twice|lost|missing"
    r"|problems?|issues?|refuses|rejected|declined|dropp(?:ed|ing)|drops|invalid"
    r"|kicked|cuts? (?:out|off)|cutting|freez(?:es|ing)|hangs|bounced|dead|down|dark"
    r"|offline|out|without|none|nothing|nobody|unreachable|locked)\b|n't\b"
    # "Do you know that the entire town has no line?" is not only a question.
    r"|\b(?:whole|entire|every|everyone|everybody|all of|no one)\b"
)
_GREETING = re.compile(
    r"(?:(?:hi|hello|hey|dear|good|day|morning|afternoon|evening|please|and|also|so"
    r"|there|team|all)\b\s*)*"
)
# "Why" and "when will" often report a fault, so they are not on the list.
_REQUEST = re.compile(
    r"(?:how (?:do|can|to|much|long|many|does|would)|what(?! an? )|which|where|who"
    r"|(?:is|are) (?:there|it|you(?! aware))|do(?:es)? (?:you(?! (?:know|reali[sz]e))"
    r"|i|the|your)"
    r"|(?:can|could|may|would) (?:i|we|you (?:please )?(?:send|tell|explain|recommend"
    r"|advise|give))|will (?:you|there)"
    r"|(?:e-?mail|give|forward|resend|send|tell) me|update|change|add|remove|cancel"
    r"|explain|advise"
    r"|(?:i|we)(?: would|'d)? (?:want|like|wish|need) to (?:know|ask|update|change|add"
    r"|upgrade|downgrade|cancel|order|sign up|move|buy|apply|compliment|thank)"
    r"|thanks?|thank you|(?:just )?(?:wondering|curious)"
    r"|(?:i have |i've got |just )?(?:a |quick )*(?:question|query|enquiry)"
    r" (?:about|on|regarding))\b"
)
_FINE_NOW = re.compile(
    r"\b(?:is|are|it's|works?|working) (?:all )?(?:fine|ok|okay|good|well|perfectly"
    r"|normally|again)(?: again)? now\b"
)
_NEGATED = re.compile(r"\b(?:not|never|none|nothing|nobody|no|cannot)\b|n't\b")
_IN_THE_PAST = re.compile(r"\b(?:was|were|went|had)\b")
_AT_PRESENT = re.compile(r"\b(?:is|are|has|have|still|no|nothing|nobody|cannot)\b|n't\b")
# "There are no outages affecting all customers", up to the next clause
_DENIAL = re.compile(
    rf"(?:\b(?:there )?(?:is|are|was|were) )?(?:{DENIED_OUTAGE.pattern})"
    r"(?: (?:affecting|for|in|at|near|on)\b(?: \w+){{0,6}})?",
    DENIED_OUTAGE.flags,
)
_PLANNED = re.compile(
    r"(?:the |a )?(?:planned|scheduled) (?:outage|maintenance|downtime|work)\b"
)


def _is_harmless(clause):
    """Tell whether a clause is a courtesy, a question, a denial or good news."""

    clause = _GREETING.sub("", clause, count=1)
    fine = _FINE_NOW.search(clause) and not _NEGATED.search(clause)

    return bool(
        fine
        or COURTESY.fullmatch(clause)
        or COURTESY.fullmatch(RESOLVED.sub(" ", clause))
        or COURTESY.fullmatch(_DENIAL.sub(" ", clause))
        or (_PLANNED.match(clause) and not _AT_PRESENT.search(clause))
        or (_REQUEST.match(clause) and not _FAULT.search(clause))
    )


def reports_a_fault(description):
    """Tell whether a ticket describes something that may be wrong now."""

    text = description.lower().replace("\u2019", "'")
    clauses = [" ".join(item.split()) for item in _CLAUSE_END.split(text)]
    clauses = [item for item in clauses if not COURTESY.fullmatch(item)]
    remaining = [item for item in clauses if not _is_harmless(item)]

    if remaining and _FINE_NOW.search(clauses[-1]) and _is_harmless(clauses[-1]):
        # "My internet was off this morning, but it is fine now"
        remaining = [
            item for item in remaining
            if _AT_PRESENT.search(item) or not _IN_THE_PAST.search(item)
        ]

    return bool(remaining)


def combine_with_examples(classification, suggestion):
    """Return the classification with the category and priority of similar examples.

    suggestion is a (category, priority) pair, or None. The higher priority wins,
    because missing a serious fault costs more than checking a small one.
    """

    if not suggestion:
        return classification

    category, priority = suggestion
    ruled = classification["priority"]

    if not reports_a_fault(str(classification["description"])):
        priority = ruled

    if (
        category == "Billing"
        and classification["category"] == "Connectivity"
        and ruled in ("High", "Critical")
    ):
        # "My internet is down and I want my bill refunded": the fault comes first.
        category = "Connectivity"

    return {
        **classification,
        "category": category,
        "priority": highest_severity(ruled, priority),
        "classification_method": "Rules and examples",
    }
