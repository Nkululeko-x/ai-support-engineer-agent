
from modules.masking import mask_sensitive
from modules.utils import make_report_id, utc_now


def generate_incident_report(
    ticket, classification, recommendations, escalation, suggested_response=None
):
    """Generate a structured technical incident report."""

    report = {
        "report_id": make_report_id("INC"),
        "created_at": utc_now().isoformat(),
        "incident_description": mask_sensitive(ticket.get("description") or ""),
        "category": classification.get("category", "Unknown"),
        "priority": classification.get("priority", "Unknown"),
        "classification_method": classification.get(
            "classification_method", "Unknown"
        ),
        "troubleshooting_recommendations": [
            item["document"] for item in recommendations
        ],
        "recommendation_sources": [
            {
                "title": item.get("title", ""),
                "source": item.get("source", ""),
                "similarity": item.get("similarity")
            }
            for item in recommendations
        ],
        "escalation_guidance": escalation,
        "suggested_response": suggested_response,
        "status": "Open"
    }

    return report


def generate_consolidated_report(
    description,
    classification,
    logs,
    correlation,
    recommendations,
    escalation,
    suggested_response,
):
    """Generate one report from a ticket, its logs and their correlation."""

    return {
        "report_id": make_report_id("CIR"),
        "created_at": utc_now().isoformat(),
        "status": "Open",
        "severity": correlation["severity"],
        "severity_reason": correlation["severity_reason"],
        "ticket": {
            "description": mask_sensitive(description),
            "category": classification["category"],
            "priority": classification["priority"],
            "classification_method": classification["classification_method"],
        },
        "log_analysis": {
            key: logs[key]
            for key in (
                "report_id",
                "severity",
                "total_logs",
                "critical_count",
                "error_count",
                "warning_count",
                "info_count",
                "unclassified_count",
                "repeated_errors",
                "patterns",
                "suggestions",
            )
        },
        "correlated_findings": correlation["findings"],
        "connections": correlation["connections"],
        "recommended_action": correlation["recommended_action"],
        "troubleshooting_recommendations": recommendations,
        "escalation_guidance": escalation,
        "suggested_response": suggested_response,
    }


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
