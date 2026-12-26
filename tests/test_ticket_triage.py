import unittest

from modules.ticket_triage import classify_ticket


class TestTicketTriage(unittest.TestCase):

    def test_major_outage(self):
        ticket = {
            "description": "Multiple customers reporting a major outage"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["category"], "Connectivity")
        self.assertEqual(result["priority"], "Critical")

    def test_billing_issue(self):
        ticket = {
            "description": "Customer reports an incorrect invoice"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["category"], "Billing")

    def test_router_disconnect(self):
        ticket = {
            "description": "Customer router frequently disconnects"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["category"], "Connectivity")
        self.assertEqual(result["priority"], "Medium")

    def test_service_activation(self):
        ticket = {
            "description": "Customer cannot activate their service"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["category"], "Provisioning")

    def test_portal_login(self):
        ticket = {
            "description": "Customer cannot log in to the portal"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["category"], "App/Portal")

    def test_classification_method(self):
        ticket = {
            "description": "Customer has no internet connection"
        }

        result = classify_ticket(ticket)

        self.assertEqual(
            result["classification_method"],
            "Rule-based"
        )

    def test_multiple_customers_intermittent_is_high(self):
        ticket = {
            "description": (
                "Multiple customers reporting intermittent "
                "internet connectivity"
            )
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["priority"], "High")

    def test_no_internet_is_high(self):
        ticket = {
            "description": "Customer has no internet connection"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["priority"], "High")

    def test_intermittent_connection_is_medium(self):
        ticket = {
            "description": "Customer reports intermittent connection"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["priority"], "Medium")

    def test_routine_request_is_low(self):
        ticket = {
            "description": "Customer requests an account information update"
        }

        result = classify_ticket(ticket)

        self.assertEqual(result["priority"], "Low")


if __name__ == "__main__":
    unittest.main()
