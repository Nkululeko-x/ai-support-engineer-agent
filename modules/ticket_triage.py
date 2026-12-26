
def classify_ticket(ticket):
    """
    Classify a support ticket using keyword-based rules.
    """

    description = str(ticket.get("description", "")).lower()

    # Define ticket categories and their keywords
    categories = {
        "Connectivity": [
            "no internet",
            "offline",
            "connection",
            "disconnect",
            "packet loss",
            "major outage",
            "complete outage",
            "service down"
        ],

        "Billing": [
            "invoice",
            "billing",
            "payment",
            "charged",
            "refund"
        ],

        "Provisioning": [
            "activation",
            "provisioning",
            "service activation",
            "not activated",
            "activate their service"
        ],

        "App/Portal": [
            "portal",
            "login",
            "password",
            "application",
            "app error"
        ],

        "Hardware/Router": [
            "router",
            "ont",
            "modem",
            "device",
            "wifi"
        ]
    }

    # Identify the ticket category
    category = "Other"

    for name, keywords in categories.items():
        if any(keyword in description for keyword in keywords):
            category = name
            break

        # Determine ticket priority

    critical_keywords = [
        "major outage",
        "complete outage",
        "widespread outage",
        "network-wide outage",
        "entire area offline",
        "total service outage"
    ]

    high_keywords = [
        "multiple customers",
        "no internet",
        "no service",
        "unable to connect",
        "service down",
        "cannot access the internet"
    ]

    medium_keywords = [
        "intermittent",
        "slow",
        "degraded",
        "frequently disconnects",
        "frequent disconnections",
        "unstable connection"
    ]

    if any(word in description for word in critical_keywords):
        priority = "Critical"

    elif any(word in description for word in high_keywords):
        priority = "High"

    elif any(word in description for word in medium_keywords):
        priority = "Medium"

    else:
        priority = "Low"

    # Return classification results
    return {
        "category": category,
        "priority": priority,
        "description": ticket.get("description", ""),
        "classification_method": "Rule-based"
    }
