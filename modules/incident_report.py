
from datetime import datetime, timezone


def generate_incident_report(ticket, classification, recommendations, escalation):
    """Generate a structured technical incident report."""

    report = {
        "report_id": (
            "INC-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        ),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "incident_description": ticket.get("description", ""),
        "category": classification.get("category", "Unknown"),
        "priority": classification.get("priority", "Unknown"),
        "classification_method": classification.get(
            "classification_method", "Unknown"
        ),
        "troubleshooting_recommendations": [
            item["document"] for item in recommendations
        ],
        "escalation_guidance": escalation,
        "status": "Open"
    }

    return report


def display_incident_report(report):
    """Display the incident report in a readable format."""

    print("\n" + "=" * 60)
    print("TECHNICAL INCIDENT REPORT")
    print("=" * 60)

    print(f"Report ID: {report['report_id']}")
    print(f"Created: {report['created_at']}")
    print(f"Status: {report['status']}")

    print("\nINCIDENT DETAILS")
    print("-" * 60)
    print(f"Description: {report['incident_description']}")
    print(f"Category: {report['category']}")
    print(f"Priority: {report['priority']}")

    print("\nTROUBLESHOOTING RECOMMENDATIONS")
    print("-" * 60)

    for index, recommendation in enumerate(
        report["troubleshooting_recommendations"], start=1
    ):
        print(f"\nRecommendation {index}:")
        print(recommendation)

    print("\nESCALATION GUIDANCE")
    print("-" * 60)
    print(report["escalation_guidance"])

    print("\n" + "=" * 60)


if __name__ == "__main__":

    sample_ticket = {
        "description": (
            "Multiple customers reporting intermittent internet "
            "connection problems."
        )
    }

    sample_classification = {
        "category": "Connectivity",
        "priority": "Critical",
        "classification_method": "Rule-based"
    }

    sample_recommendations = [
        {
            "document": (
                "Check ONT signal indicators and review network monitoring."
            )
        }
    ]

    sample_escalation = (
        "Escalate immediately to Network Operations."
    )

    report = generate_incident_report(
        sample_ticket,
        sample_classification,
        sample_recommendations,
        sample_escalation
    )

    display_incident_report(report)
