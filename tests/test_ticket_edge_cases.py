import unittest

from modules.ticket_triage import classify_ticket


class TestUnusualTickets(unittest.TestCase):

    def classify(self, description):
        result = classify_ticket({"description": description})
        return result["category"], result["priority"]

    def test_keywords_match_whole_words(self):
        # "month" and "contact" contain "ont".
        self.assertEqual(
            self.classify("Please contact me next month"), ("Other", "Low")
        )
        self.assertEqual(self.classify("The ONT light is red")[0], "Hardware/Router")

    def test_strongest_category_wins(self):
        self.assertEqual(
            self.classify("Payment page in the portal shows an app login fault")[0],
            "App/Portal",
        )

    def test_connectivity_word_is_recognised(self):
        self.assertEqual(
            self.classify("Intermittent internet connectivity"),
            ("Connectivity", "Medium"),
        )

    def test_case_and_spacing_are_ignored(self):
        self.assertEqual(
            self.classify("CUSTOMER HAS   NO\nINTERNET"), ("Connectivity", "High")
        )

    def test_many_customers_with_intermittent_service(self):
        self.assertEqual(
            self.classify(
                "Multiple customers are reporting intermittent internet "
                "connectivity. Customers are experiencing frequent disconnections "
                "and some cannot access the internet. The issue appears to affect "
                "multiple users."
            ),
            ("Connectivity", "High"),
        )

    def test_missing_or_odd_descriptions(self):
        for ticket in ({}, {"description": None}, {"description": ""},
                       {"description": 12345}, {"description": "🙂🙂"}):
            result = classify_ticket(ticket)
            self.assertEqual(
                (result["category"], result["priority"]), ("Other", "Low"), ticket
            )

    def test_very_long_description(self):
        self.assertEqual(self.classify("word " * 20_000 + "refund")[0], "Billing")


if __name__ == "__main__":
    unittest.main()
