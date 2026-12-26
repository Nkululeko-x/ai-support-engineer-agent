"""Find the category and priority of a ticket.

classify_ticket uses keywords and patterns only. refine_classification then adds what
the best matching guide says, because the search understands wording that the
keywords miss.

PRIORITY_MEANINGS is the one definition of each priority. The guides, the ticket sets
in data/evaluation and the README use the same definitions.
"""

import re

from modules.utils import (
    DENIED_OUTAGE,
    SEVERITY_ORDER,
    SIGN_IN,
    drop_denied_outage,
    highest_severity,
)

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


# Used only when neither the keywords nor the search found a category. Single words
# such as "line" say little, so the first category with a match is used.
FALLBACK_CATEGORIES = {
    name: re.compile(pattern) for name, pattern in {
        "Billing": (
            r"\b(?:money|owe[sd]?|owing|overdue|paid|bank|eft|deposit|deducted"
            r"|over-?paid|statement|r ?\d[\d ,.]*)\b.*\b(?:card|account|month|back|paid"
            r"|owe[sd]?|owing|twice|deducted|statement|overdue)\b"
            r"|\b(?:deducted|took|taken) (?:r ?\d|money|twice)"
        ),
        "Provisioning": (
            r"\b(?:signed up|go live|gone live|still pending|new (?:line|service|order)"
            r"|upgraded?|downgraded?)\b"
            r"|\b(?:plan|package|bundle)\b.*\b(?:still|changed?|moved|switched)\b"
            r"|\b(?:changed?|moved|switched)\b.*\b(?:plan|package|bundle)\b"
        ),
        "Hardware/Router": r"\b(?:wireless|red light|lights? (?:is|are|keeps?)|los|white box)\b",
        "App/Portal": (
            r"\b(?:your (?:web)?site|online account|log(?:ged)? (?:in|out)|locked out"
            r"|certificate|server|database)\b"
        ),
        "Connectivity": (
            r"\b(?:the|my|our|her|his|their) (?:line|net|fibre)\b"
            r"|\b(?:mbps|speed test|buffer(?:s|ing)?|ping|vpn|dns|streaming"
            r"|online (?:games?|meetings?)|video calls?|downloads?|downloading"
            r"|uploads?|uploading|maintenance)\b"
        ),
    }.items()
}

# Several people or homes, whatever has happened to them
_NUMBER = r"(?:[1-9]\d|\d{1,3}(?:[ ,]\d{3})+|\d{3,})"
_PEOPLE = (
    r"(?:customers?|clients?|subscribers?|users?|people|homes|households|houses"
    r"|neighbours?|neighbors?|residents?|tenants?|employees|colleagues|units)"
)
MANY_PEOPLE = re.compile(
    rf"{_MANY}"
    rf"|(?<!not )\b(?:multiple|several|many|lots of|all(?: of)?(?: the| our| my)?"
    rf"|hundreds of|thousands of|dozens of|{_NUMBER}(?: \w+)?) {_PEOPLE}\b"
    r"|\b(?:nobody|no one|no-one|none of us|everyone|everybody|all of us) (?:here )?"
    r"(?:in|at|on|from|can|could|is|are|has|have|lost)\b"
    r"(?! (?:my|our|the) (?:house|home|family|flat|household)\b)"
    # "Nobody has contacted me" is about our service and not about many people.
    r"(?! (?:\w+ )?(?:contacted|called|phoned|replied|responded|answered|answering"
    r"|helped|help|helping|tell|told|come|came|arrived|explain|explained|got back)\b)"
    r"|(?<!not all )\b(?:customers|users|clients|subscribers) (?:in|at|from|on|across"
    r"|all over|throughout|cannot|can't|can not|are|have|report|say|get|see|lost)\b"
    r"|\b(?:whole|entire) (?:region|country|province|complex|block|network|ring)\b"
    rf"|\b(?:whole|entire) {_AREA}\b"
    r"|\b(?:the|my|our) neighbou?rs?\b[^.!?]{0,40}\b(?:too|also|same|as well|down|off)\b"
)
# "My neighbours are fine" says that the fault is not widespread.
_OTHERS_FINE = re.compile(
    r"\b(?:neighbou?rs?|next door|(?:everyone|everybody|everything) else"
    r"|other (?:people|houses|homes|customers|flats|units))\b[^.!?]{0,50}"
    r"(?:\b(?:fine|ok|okay|normal(?:ly)?|unaffected|not affected|(?<!not )back)\b"
    r"|(?<!not )(?<!n't )\bwork(?:s|ing)?\b"
    r"|\b(?:has|have|got) (?:internet|service|a connection|no (?:problems?|issues?))\b)"
)
_POOR_SERVICE = re.compile(
    r"\b(?:intermittent(?:ly)?|slow(?:ly|er)?|degraded|unstable|poor|drops|dropping"
    r"|disconnect(?:s|ing|ions?)|on and off|lag(?:s|gy|ging)?|latency|packet loss"
    r"|comes and goes|coming and going|now and then|from time to time|sometimes"
    r"|every few (?:minutes|hours))\b"
)
# Equipment and software that belong to the provider and not to a customer
_CORE_NETWORK = re.compile(
    r"\b(?:(?:core|access|edge|distribution|border) (?:routers?|switch(?:es)?)"
    r"|backbone|base station|network site)\b"
)
_INTERNAL_SYSTEM = re.compile(
    r"\b(?:nginx|apache|tomcat|mysql|postgres\w*|redis|kafka|rabbitmq|kubernetes"
    r"|docker|cron ?jobs?|backup jobs?|(?:web|app|db|api|mail|file|billing|reporting)"
    r"[ -]?servers?(?:-\d+)?|(?:web|app|db|api)-?\d{1,3})\b"
)
_OWN_WEBSITE = re.compile(
    r"\b(?:your|the|self-service|customer) (?:\w+[ -])?(?:website|site|portal|app)\b"
)
# Everyone needs this, like the portal, the app and sign-in.
_PAYMENT_SYSTEM = re.compile(r"\bpayment (?:gateway|system|service|page|provider)\b")
_EVERYONE = re.compile(
    r"\b(?:all|every|nobody|no one|everyone|everybody|whole|entire|across)\b"
)
_PLANNED = re.compile(
    r"\b(?:planned|scheduled) (?:\w+ )?(?:outages?|maintenance|work|downtime|upgrades?)\b"
    r"|\boutage notifications?\b|\bnewsletter\b"
)
_REPAYMENT = re.compile(r"\b(?:refund(?:s|ed)?|credit(?:s|ed)?|compensat(?:e|ed|ion))\b")
# Without one of these words, "I have no service" is a fault and not an order.
_ORDER = re.compile(
    r"\b(?:install\w*|order\w*|activat\w*|sign(?:ed)? up|new|upgrad\w*|downgrad\w*"
    r"|packages?|plans?|bundles?|moved|switch(?:ed)?|changed?|go live|gone live"
    r"|technician|applied|joined|provision\w*)\b"
)
# One customer who has nothing at all
_NOTHING_WORKS = re.compile(
    r"\bnothing (?:works|worked|has worked|is working|connects|will connect)\b"
    r"(?! on (?:the|your|my) (?:app|page|portal|site|website)\b)"
    r"|\b(?:line|internet|fibre|connection|service)\b[^.!?]{0,30}\b(?:dead|gone)\b"
    r"|\b(?:completely|totally) (?:cut off|dead|down)\b"
    r"|\blost (?:its|our|my|their|the|all) (?:internet|connection|service|signal)\b"
    r"(?! (?:password|agreement|details|account|number|contract)\b)"
)
_FAULT = re.compile(
    r"\b(?:not|never|cannot|cant|broken|wrong|fail(?:s|ed|ing|ure)?|errors?|faulty"
    r"|crash(?:es|ed|ing)?|slow(?:ly|er)?|stuck|stopped|keeps|still|twice|lost|missing"
    r"|problems?|issues?|refuses|rejected|declined|dropp(?:ed|ing)|drops|invalid"
    r"|kicked|falls? (?:over|away)|cuts? (?:out|off)|cutting|freez(?:es|ing)|hangs"
    r"|bounced|dead|down|unreachable|refus(?:es|ed|ing)"
    r"|takes? (?:\w+ ){0,3}(?:minutes|hours|ages|forever))\b|n't\b"
)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")
# "Why" and "when will" often report a fault, so they are not on the list.
_REQUEST = re.compile(
    r"\W*(?:(?:hi|hello|hey|good (?:day|morning|afternoon|evening)|please|and|also|so)\b"
    r"[\s,]*(?:there|team|all)?[\s,]*)*"
    r"(?:how (?:do|can|to|much|long|many|does|would)|what|which|where|who"
    r"|(?:is|are) (?:there|it|you)|do(?:es)? (?:you|i|the|your)"
    r"|(?:can|could|may|would) (?:i|we|you (?:please )?(?:send|tell|explain|recommend"
    r"|advise|give))|will (?:you|there)"
    r"|(?:e-?mail|give|forward|resend) me|send|tell|update|change|add|remove|cancel|explain|advise"
    r"|(?:i|we)(?: would|'d)? (?:want|like|wish|need) to (?:know|ask|update|change|add"
    r"|upgrade|downgrade|cancel|order|sign up|move|buy|apply|compliment|thank)"
    r"|thanks?|thank you|(?:just )?(?:wondering|curious)"
    r"|(?:i have |i've got |just )?(?:a |quick )*(?:question|query|enquiry)"
    r" (?:about|on|regarding))\b"
)
_FINE_NOW = re.compile(
    r"\b(?:is|are|it's|works?|working|been) (?:all )?(?:fine|ok|okay|good|well|perfectly"
    r"|normally|again)(?: again)?(?: now| since)\b"
)


def is_only_a_request(description):
    """Tell whether every sentence asks for something and none reports a fault."""

    sentences = [
        item for item in _SENTENCE.findall(description) if re.search(r"\w", item)
    ]
    return bool(sentences) and all(
        COURTESY.fullmatch(item)
        or (_REQUEST.match(item) and not _FAULT.search(item))
        for item in sentences
    )


def guide_field(document, name):
    """Return a value such as 'Category' from the top of a guide section."""

    match = re.search(rf"^{re.escape(name)}: *(.+?) *$", document, re.M)
    return match[1] if match else None


def _usable_guide(classification, description, document):
    """Return the category and usual priority of a guide, or (None, None).

    The search compares meaning and not facts, so its best match can describe a
    different kind of problem. These are the cases where the rules know better.
    """

    category = guide_field(document, "Category")
    usual = guide_field(document, "Usual priority")
    ruled = classification["category"]
    urgent = classification["priority"] != "Low"

    if category not in CATEGORIES or usual not in SEVERITY_ORDER:
        return None, None

    unusable = (
        # A stated loss of service for a whole area
        (classification["priority"] == "Critical" and category != ruled)
        # A fault that is also about the bill: the fault comes first.
        or (category == "Billing" and urgent and ruled == "Connectivity")
        or (category == "Provisioning" and not _ORDER.search(description))
        # "No internet" is worse than the weak signal the guide describes.
        or (
            category == "Hardware/Router" and usual == "Medium"
            and ruled == "Connectivity" and classification["priority"] == "High"
        )
        or (category != "App/Portal" and _INTERNAL_SYSTEM.search(description))
        or (category == "Hardware/Router" and _CORE_NETWORK.search(description))
        # A slow website of ours is not a slow line.
        or (
            category == "Connectivity" and ruled == "App/Portal"
            and _OWN_WEBSITE.search(description)
        )
        # A battery, or a bank's website
        or (ruled == "Other" and NOT_A_CHARGE.search(description))
        or re.search(r"\b(?:internet|online) banking\b", description)
    )

    current_outage = re.search(_OUTAGE, description) and not RESOLVED.search(description)

    if usual == "Critical" and not (_is_widespread(description) or current_outage):
        # "My wifi is down" is close in meaning to an outage, but it is one customer.
        unusable = unusable or ruled not in ("Other", category)
        usual = "High"

    return (None, None) if unusable else (category, usual)


def _is_widespread(description):
    return bool(
        MANY_PEOPLE.search(description) and not _OTHERS_FINE.search(description)
    )


def _refine_priority(description, priority, usual, category):
    """Return the priority for a ticket that reports something."""

    has_category = category != "Other"
    poor_service = _POOR_SERVICE.search(description)
    levels = [priority, usual or "Low"]

    if usual == "High" and category == "Connectivity" and poor_service:
        # "The internet comes and goes" is close to the guide for no internet.
        levels[1] = "Medium"
    if has_category and _FAULT.search(description) and (
        _CORE_NETWORK.search(description) or _INTERNAL_SYSTEM.search(description)
    ):
        levels.append("High")

    if has_category and _FAULT.search(description):
        levels.append("Medium")
    if has_category and _NOTHING_WORKS.search(description):
        levels.append("High")

    found = highest_severity(*levels)

    if _PLANNED.search(description):
        return priority
    if _REPAYMENT.search(description):
        # Money back for a fault that is over. A current fault has its own priority.
        return highest_severity(priority, "Medium" if found != "Low" else "Low")
    if _is_widespread(description):
        # A poor service for many people is High, and a lost one is Critical.
        found = {"Medium": "High", "High": "Critical"}.get(found, found)
        shared_system = category == "App/Portal" or _PAYMENT_SYSTEM.search(description)

        if found == "High" and shared_system and _EVERYONE.search(description):
            found = "Critical"
    if found == "Critical" and priority != "Critical" and poor_service:
        return "High"

    return found


def refine_classification(classification, matches):
    """Improve a rule-based result with the best matching guide.

    matches are knowledge-base results, best match first.
    """

    original = str(classification["description"]).lower()
    description = drop_denied_outage(original)
    category, priority = classification["category"], classification["priority"]
    document = matches[0]["document"] if matches else ""
    guide_category, usual = _usable_guide(classification, description, document)
    method = classification["classification_method"]

    if usual in ("High", "Critical") and DENIED_OUTAGE.search(original):
        # "There are no outages affecting all customers"
        usual = None

    if guide_category:
        category = guide_category
        method = "Search and rules"
    elif _INTERNAL_SYSTEM.search(description):
        category = "App/Portal"
    elif _CORE_NETWORK.search(description):
        category = "Connectivity"
    elif category == "Other":
        category = next(
            (
                name for name, pattern in FALLBACK_CATEGORIES.items()
                if pattern.search(description)
            ),
            "Other",
        )

    over = _FINE_NOW.search(description) or (
        RESOLVED.search(description)
        and COURTESY.fullmatch(RESOLVED.sub(" ", description))
    )

    if not over and not is_only_a_request(description):
        priority = _refine_priority(description, priority, usual, category)

    return {
        **classification,
        "category": category,
        "priority": priority,
        "classification_method": method,
    }
