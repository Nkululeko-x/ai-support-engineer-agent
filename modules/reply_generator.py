"""Draft support replies built from templates and knowledge-base guidance.

No language model writes these replies. Every draft must be read and completed
by a person: text in [square brackets] marks what the reviewer has to fill in.
"""

from modules.knowledge_base import section_lines

REVIEW_STATUS = "Draft - requires human review"

MAX_STEPS = 5

OPENINGS = {
    "Critical": (
        "Thank you for reporting this. We understand how serious the impact is "
        "and are treating it as a critical incident."
    ),
    "High": (
        "Thank you for contacting us. We are sorry for the disruption and are "
        "treating your request as high priority."
    ),
    "Medium": (
        "Thank you for contacting us. We are sorry for the inconvenience and "
        "would like to help you resolve this."
    ),
    "Low": "Thank you for contacting us. We are happy to help with your request.",
}

STEP_INTROS = {
    "Critical": "While we investigate, please note the following:",
    "High": "These steps will help us find the cause quickly:",
    "Medium": "Please try these steps and tell us the result:",
    "Low": "These steps may help:",
}

NEXT_STEPS = {
    "Critical": (
        "This needs our incident team's attention. We will send you the next "
        "update by [time of next update]."
    ),
    "High": (
        "If the problem continues after these steps, reply to this message and "
        "we will escalate it. We will contact you by [time of next update]."
    ),
    "Medium": (
        "If the problem continues or gets worse, reply to this message with "
        "what you found and we will investigate further."
    ),
    "Low": "If you need anything else, reply to this message.",
}

SUBJECTS = {
    "Connectivity": "Your internet connection",
    "Billing": "Your billing query",
    "Provisioning": "Your service activation",
    "App/Portal": "Your portal or app query",
    "Hardware/Router": "Your router or equipment",
}


def generate_reply(classification, recommendations, customer_name=""):
    """Create a draft customer reply that matches the ticket priority."""

    priority = classification.get("priority", "Low")
    if priority not in OPENINGS:
        priority = "Low"

    # Only the best match is used: steps for a different problem would confuse
    # the customer. Internal checks are never copied into the reply.
    best = recommendations[0] if recommendations else None
    steps = section_lines(best["document"], "Customer steps") if best else []
    steps = steps[:MAX_STEPS]

    paragraphs = [
        f"Dear {' '.join(customer_name.split()) or '[customer name]'},",
        OPENINGS[priority],
    ]

    if steps:
        numbered = "\n".join(
            f"{index}. {step}" for index, step in enumerate(steps, start=1)
        )
        paragraphs.append(f"{STEP_INTROS[priority]}\n{numbered}")
    else:
        paragraphs.append(
            "To help us investigate, please tell us when this started, what you "
            "were doing at the time, and the exact wording of any error message."
        )

    paragraphs += [
        NEXT_STEPS[priority],
        "Kind regards,\n[agent name]\nTechnical Support",
    ]

    return {
        "status": REVIEW_STATUS,
        "priority": priority,
        "subject": (
            f"{SUBJECTS.get(classification.get('category'), 'Your support request')}"
            " - [ticket number]"
        ),
        "body": "\n\n".join(paragraphs),
        "source": best["source"] if best and steps else None,
    }
