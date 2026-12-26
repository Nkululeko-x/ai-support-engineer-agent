from modules.knowledge_base import KnowledgeBase
from modules.masking import remove_invisible
from modules.response_generator import generate_response
from modules.ticket_triage import classify_ticket, combine_with_examples
from modules.utils import drop_denied_outage

ESCALATION_GUIDANCE = {
    "Critical": (
        "Escalate immediately to the appropriate incident "
        "management or Network Operations team."
    ),
    "High": (
        "Prioritise investigation and escalate to the "
        "appropriate technical support team if unresolved."
    ),
    "Medium": (
        "Investigate the issue and monitor for recurring "
        "or worsening symptoms."
    ),
    "Low": "Follow standard troubleshooting procedures.",
}


class RecommendationEngine:

    def __init__(self, knowledge_base=None):
        self.knowledge_base = knowledge_base or KnowledgeBase()

    def analyse_ticket(self, ticket):
        """Classify a ticket, find guidance and draft a reply."""

        # Invisible characters could split a word such as "outage".
        description, _ = remove_invisible(str(ticket.get("description") or ""))
        ticket = {**ticket, "description": description}
        # "There is no outage" should not find the outage guide.
        wording = drop_denied_outage(description)
        classification = combine_with_examples(
            classify_ticket(ticket), self.knowledge_base.suggest_labels(wording)
        )
        recommendations = self.knowledge_base.search(wording, limit=3)

        return {
            "classification": classification,
            "recommendations": recommendations,
            "escalation": ESCALATION_GUIDANCE[classification["priority"]],
            "suggested_response": generate_response(
                description,
                classification,
                recommendations,
                str(ticket.get("customer_name") or "")
            )
        }


if __name__ == "__main__":

    engine = RecommendationEngine()
    engine.knowledge_base.load_documents()

    # Synthetic support ticket for testing
    result = engine.analyse_ticket({
        "description": (
            "Customer reports intermittent internet connection "
            "and frequent disconnections."
        )
    })

    print("\nTICKET CLASSIFICATION")
    print(result["classification"])

    print("\nTROUBLESHOOTING RECOMMENDATIONS")
    for recommendation in result["recommendations"]:
        print(
            f"- {recommendation['title']} "
            f"({recommendation['source']}, {recommendation['similarity']})"
        )

    print("\nESCALATION GUIDANCE")
    print(result["escalation"])

    print("\nSUGGESTED REPLY")
    print(result["suggested_response"]["body"])
