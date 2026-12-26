
from modules.ticket_triage import classify_ticket
from modules.knowledge_base import KnowledgeBase


class RecommendationEngine:

    def __init__(self):
        self.knowledge_base = KnowledgeBase()

    def analyse_ticket(self, ticket):
        """Classify a ticket and retrieve troubleshooting guidance."""

        classification = classify_ticket(ticket)

        description = ticket.get("description", "")

        search_results = self.knowledge_base.search(
            description,
            limit=3
        )

        if classification["priority"] == "Critical":
            escalation = (
                "Escalate immediately to the appropriate incident "
                "management or Network Operations team."
            )

        elif classification["priority"] == "High":
            escalation = (
                "Prioritise investigation and escalate to the "
                "appropriate technical support team if unresolved."
            )

        elif classification["priority"] == "Medium":
            escalation = (
                "Investigate the issue and monitor for recurring "
                "or worsening symptoms."
            )

        else:
            escalation = (
                "Follow standard troubleshooting procedures."
            )

        return {
            "classification": classification,
            "recommendations": search_results,
            "escalation": escalation
        }


if __name__ == "__main__":

    engine = RecommendationEngine()

    # Synthetic support ticket for testing
    ticket = {
        "description": (
            "Customer reports intermittent internet connection "
            "and frequent disconnections."
        )
    }

    # Load the knowledge base
    engine.knowledge_base.load_documents()

    result = engine.analyse_ticket(ticket)

    print("\nTICKET CLASSIFICATION")
    print("---------------------")
    print(result["classification"])

    print("\nTROUBLESHOOTING RECOMMENDATIONS")
    print("--------------------------------")

    for recommendation in result["recommendations"]:
        print("\n", recommendation["document"])
        print("Distance:", recommendation["distance"])

    print("\nESCALATION GUIDANCE")
    print("------------------")
    print(result["escalation"])
