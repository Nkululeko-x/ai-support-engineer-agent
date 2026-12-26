"""Draft support responses built from templates and knowledge-base guidance.

No language model writes these responses, and nothing is sent automatically.
Every draft must be read and completed by a person: text in [square brackets]
marks what the reviewer has to fill in.
"""

import re

from modules.knowledge_base import section_lines

REVIEW_STATUS = "Draft - requires human review"

MAX_STEPS = 5
MAX_CAUSES = 3

# The first wording found in the ticket describes the issue in the opening line.
ISSUE_WORDING = {
    "Connectivity": (
        (r"outage", "the service outage"),
        (r"intermittent|disconnect|drops|dropping|unstable",
         "the intermittent connectivity issue"),
        (r"slow|latency|lag\b|packet loss", "the slow connection"),
        (r"no internet|offline|cannot access|unable to connect",
         "the loss of internet service"),
        (r"", "the connectivity issue"),
    ),
    "Billing": (
        (r"refund", "your refund request"),
        (r"payment|paid", "the payment issue"),
        (r"", "your billing query"),
    ),
    "Provisioning": ((r"", "the service activation issue"),),
    "App/Portal": (
        (r"log ?in|password|sign ?in", "the sign-in issue"),
        (r"", "the portal or app issue"),
    ),
    "Hardware/Router": ((r"", "the issue with your equipment"),),
}

SUBJECTS = {
    "Connectivity": "Your internet connection",
    "Billing": "Your billing query",
    "Provisioning": "Your service activation",
    "App/Portal": "Your portal or app query",
    "Hardware/Router": "Your router or equipment",
}

URGENCY = {
    "Critical": (
        " We understand how serious the impact is and are treating this as a "
        "critical incident."
    ),
    "High": (
        " We are sorry for the disruption and are treating this as a high "
        "priority."
    ),
    "Medium": " We are sorry for the inconvenience.",
    "Low": "",
}

STEP_INTROS = {
    "Critical": "While we investigate, please note the following:",
    "High": "These steps will help us find the cause quickly:",
    "Medium": "We recommend these steps:",
    "Low": "These steps may help:",
}

ESCALATION = {
    "Critical": (
        "Because of the impact, this case needs to be escalated to our incident "
        "team for immediate investigation. We will send you an update by "
        "[time of next update]."
    ),
    "High": (
        "If these steps do not help, the case should be escalated to our "
        "technical team as a priority. We will contact you by "
        "[time of next update]."
    ),
    "Medium": (
        "If the issue persists, the case should be escalated for further "
        "technical investigation. Please reply with the results of these steps."
    ),
    "Low": "If you still need help, reply to this message and we will look further.",
}


def _describe_issue(description, category):
    for pattern, wording in ISSUE_WORDING.get(category, ()):
        if re.search(pattern, description, re.I):
            return wording

    return "this issue"


def _lower_first(text):
    """Lower the first letter, but keep names such as 'ONT' unchanged."""

    if text[1:2].isupper():
        return text
    return text[:1].lower() + text[1:]


def _join(items):
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} or {items[-1]}"


def _describe_findings(document, related_log_events):
    """Explain what is known so far without presenting a cause as confirmed.

    "Possible causes" in a guide is written for engineers and can name internal
    systems, so only "Causes to share with the customer" is used here.
    """

    causes = section_lines(document, "Causes to share with the customer")
    causes = [_lower_first(cause) for cause in causes[:MAX_CAUSES]]

    if causes:
        noun = "this possible cause" if len(causes) == 1 else "these possible causes"
        findings = (
            "Our first review, based on the details in your report, points to "
            f"{noun}: {_join(causes)}."
        )
    elif document:
        findings = "We are looking into what you reported."
    else:
        findings = (
            "We do not have enough information yet to identify a likely cause."
        )

    if related_log_events:
        findings += (
            " Our system logs also show events that may be connected, and these "
            "need to be checked."
        )

    if document:
        findings += " We have not confirmed the cause yet."

    return findings


def generate_response(
    description,
    classification,
    recommendations,
    customer_name="",
    related_log_events=False,
):
    """Create a draft customer response for a ticket.

    recommendations are knowledge-base results, best match first.
    """

    category = classification.get("category")
    priority = classification.get("priority", "Low")
    if priority not in URGENCY:
        priority = "Low"

    # Only the best match is used: steps for a different problem would confuse
    # the customer. Internal checks and causes are never copied into the response.
    best = recommendations[0] if recommendations else None
    document = best["document"] if best else ""
    steps = section_lines(document, "Customer steps")[:MAX_STEPS]

    if steps:
        step_text = f"{STEP_INTROS[priority]}\n" + "\n".join(
            f"{index}. {step}" for index, step in enumerate(steps, start=1)
        )
    else:
        step_text = (
            "To help us investigate, please tell us when this started, what you "
            "were doing at the time, and the exact wording of any error message."
        )

    issue = _describe_issue(str(description or ""), category)
    name = " ".join(customer_name.split()) or "[customer name]"

    return {
        "status": REVIEW_STATUS,
        "priority": priority,
        "subject": (
            f"{SUBJECTS.get(category, 'Your support request')} - [ticket number]"
        ),
        "body": "\n\n".join([
            f"Dear {name},",
            f"Thank you for reporting {issue}.{URGENCY[priority]}",
            _describe_findings(document, related_log_events),
            step_text,
            ESCALATION[priority],
            "Kind regards,\n[agent name]\nTechnical Support",
        ]),
        "source": best["source"] if best else None,
    }
