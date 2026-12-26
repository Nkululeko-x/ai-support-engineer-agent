"""Draft support responses built from templates and knowledge-base guidance.

The wording comes from templates. modules/ai_response.py can supply other wording
for two sentences, if a person asks for it. Nothing is sent automatically.
Every draft must be read and completed by a person: text in [square brackets]
marks what the reviewer has to fill in.
"""

import re

from modules.knowledge_base import section_lines
from modules.masking import mask_sensitive
from modules.utils import SIGN_IN, drop_denied_outage

REVIEW_STATUS = "Draft - requires human review"
TEMPLATE_AUTHOR = "Template"

MAX_STEPS = 5
MAX_CAUSES = 3

# The first wording found in the ticket describes the issue in the opening line.
# Whole words only, so "flag" is not read as "lag".
ISSUE_WORDING = {
    "Connectivity": (
        (r"\boutages?\b", "the service outage"),
        (r"\b(?:intermittent\w*|disconnect\w*|drops|dropping|unstable)\b",
         "the intermittent connectivity issue"),
        (r"\b(?:slow\w*|latency|lag|lags|laggy|lagging|packet loss)\b",
         "the slow connection"),
        (r"\b(?:no internet|offline|cannot access|unable to connect)\b",
         "the loss of internet service"),
        (r"", "the connectivity issue"),
    ),
    "Billing": (
        (r"\brefund\w*", "your refund request"),
        (r"\b(?:payments?|paid)\b", "the payment issue"),
        (r"", "your billing query"),
    ),
    "Provisioning": ((r"", "the service activation issue"),),
    "App/Portal": (
        (rf"\bpasswords?\b|\b{SIGN_IN}\b", "the sign-in issue"),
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
        "Because of the impact, we will escalate this case to our incident team "
        "for immediate investigation. We will send you an update by "
        "[time of next update]."
    ),
    "High": (
        "If these steps do not help, we will escalate your case to our "
        "technical team as a priority. We will contact you by "
        "[time of next update]."
    ),
    "Medium": (
        "If the issue persists, we will escalate your case for further technical "
        "investigation. Please reply with the results of these steps."
    ),
    "Low": "If you still need help, reply to this message and we will look further.",
}


def _describe_issue(description, category):
    description = drop_denied_outage(description)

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


def _describe_findings(document, related_log_events, explanation=None):
    """Explain what is known so far without presenting a cause as confirmed.

    "Possible causes" in a guide is written for engineers and can name internal
    systems, so only "Causes to share with the customer" is used here.
    """

    causes = section_lines(document, "Causes to share with the customer")
    causes = [_lower_first(cause) for cause in causes[:MAX_CAUSES]]

    if explanation:
        findings = explanation
    elif causes:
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
    wording=None,
    written_by=TEMPLATE_AUTHOR,
):
    """Create a draft customer response for a ticket.

    recommendations are knowledge-base results, best match first. wording replaces
    the opening, the explanation and the choice of steps. Everything else, such as
    the escalation and the sign-off, always comes from the template.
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
    opening = explanation = None

    if wording:
        opening, explanation = wording["opening"], wording["explanation"]
        steps = wording["steps"]

    if steps:
        step_text = f"{STEP_INTROS[priority]}\n" + "\n".join(
            f"{index}. {step}" for index, step in enumerate(steps, start=1)
        )
    else:
        step_text = (
            "To help us investigate, please tell us when this started, what you "
            "were doing at the time, and the exact wording of any error message."
        )

    if not opening:
        issue = _describe_issue(str(description or ""), category)
        opening = f"Thank you for reporting {issue}."

    name = mask_sensitive(" ".join(customer_name.split())) or "[customer name]"

    return {
        "status": REVIEW_STATUS,
        "priority": priority,
        "subject": (
            f"{SUBJECTS.get(category, 'Your support request')} - [ticket number]"
        ),
        "body": "\n\n".join([
            f"Dear {name},",
            f"{opening}{URGENCY[priority]}",
            _describe_findings(document, related_log_events, explanation),
            step_text,
            ESCALATION[priority],
            "Kind regards,\n[agent name]\nTechnical Support",
        ]),
        "source": best["source"] if best else None,
        "guide": best["title"] if best else None,
        "customer_name": name,
        "written_by": written_by,
    }
