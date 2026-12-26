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

    def assert_all(self, expected, descriptions):
        for description in descriptions:
            with self.subTest(description=description):
                self.assertEqual(self.classify(description), expected)

    def test_everyday_wording_for_lost_service_is_high(self):
        self.assert_all(("Connectivity", "High"), (
            "My internet is down",
            "The internet is not working at all",
            "Our internet doesn\u2019t work",
            "My service has been down since this morning",
            "I cannot connect to the internet",
            "We can't get online",
            "I have been without service since Monday",
            "There is an outage in my area",
            "My broadband is not working",
            "Our internet won't work",
            "My internet has been out since morning",
            "The whole office is down",
            "Our business is offline",
            "I have lost connection",
            "The internet has been out of order all day",
            "Is there not an outage in my area?",
        ))

    def test_everyday_wording_for_unreliable_service_is_medium(self):
        self.assert_all(("Connectivity", "Medium"), (
            "My internet keeps dropping",
            "The connection drops every evening",
            "My internet has been dropping",
            "The internet keeps going down for a minute",
        ))

    def test_widespread_loss_of_service_is_critical(self):
        self.assert_all(("Connectivity", "Critical"), (
            "Outage affecting hundreds of customers",
            "All customers in the suburb are offline",
            "Fibre cable cut, whole street without service",
            "The internet is down for the entire neighbourhood",
            "Everyone in our street is offline",
        ))

    def test_similar_wording_is_not_urgent(self):
        for description in (
            "Customer wants a refund for last month's outage",
            "Is there a planned outage this weekend?",
            "There is no outage on the status page",
            "Please write down my new address",
            "All customers received the newsletter",
            "How do I update my internet package",
            "I lost my internet password",
            "I cannot access the internet banking",
            "There is no service desk number on your site",
            "The outage has been resolved, thank you",
            "This is not a major outage",
            "There was no network outage last night",
            "The shop is down the road",
            "Our business is down 20% this month",
            "The office is down with covid",
            "There is no connection between these two charges",
            "Our internet was out yesterday but it is fine now",
            "My wifi is out of range in the bedroom",
            "I lost my service agreement",
            "How do I sign up for outage notifications?",
            "Planned outage for all customers on Saturday",
            "Not all customers are offline",
            "There are no outages affecting all customers",
            "Refund for the outage that affected all customers last month",
            "The export button is not working on the page that lists all users",
        ):
            with self.subTest(description=description):
                self.assertEqual(self.classify(description)[1], "Low")

    def test_bills_and_charges_are_billing(self):
        self.assert_all(("Billing", "Low"), (
            "Question about my bill",
            "I have an unexpected charge on my account",
            "Why are there two charges this month?",
            "I was overcharged for my package",
            "Please send me a breakdown of charges",
        ))

    def test_lost_service_outranks_a_mention_of_the_bill(self):
        for description in (
            "My internet keeps dropping and I want my bill refunded",
            "My internet is down and my bill shows a charge",
        ):
            with self.subTest(description=description):
                self.assertEqual(self.classify(description)[0], "Connectivity")

    def test_other_meanings_of_charge_are_not_billing(self):
        for description in (
            "My phone won't charge",
            "The battery does not charge",
            "My phone keeps losing charge",
            "The router won't hold a charge",
            "Is installation free-of-charge?",
            "Who is in charge of installations?",
            "Is the setup free of charge?",
            "The billboard outside is broken",
        ):
            with self.subTest(description=description):
                self.assertNotEqual(self.classify(description)[0], "Billing")

    def test_fault_that_is_not_over_stays_urgent(self):
        self.assert_all(("Connectivity", "High"), (
            "The outage was resolved but my internet is down again",
            "The internet is not working until the outage is resolved",
        ))

    def test_other_fault_in_a_ticket_with_a_solved_one(self):
        for description, priority in (
            ("We have a major outage. The billing issue was resolved last week",
             "Critical"),
            ("We have no internet. The problem was fixed last week", "High"),
            ("Internet is down. Your SMS says the outage has been resolved", "High"),
            ("The outage was resolved for my neighbours, we are offline", "High"),
            ("Since the issue was fixed we have no service", "High"),
            ("Can you confirm the outage is resolved? Nothing works for me", "High"),
            ("I doubt the outage is resolved", "High"),
            ("The outage is resolved for half the town only", "High"),
            ("Hi team, the outage has been resolved. Thank you very much!", "Low"),
        ):
            with self.subTest(description=description):
                self.assertEqual(self.classify(description)[1], priority)

    def test_wifi_fault_is_medium(self):
        self.assert_all(("Hardware/Router", "Medium"), ("My wifi is down",))

    def test_sign_in_wording(self):
        for description in (
            "I cannot sign in", "My sign-in fails", "Log-in does not work",
            "I am stuck while logging in", "I can't get signed in",
            "I can't sign into my account",
        ):
            with self.subTest(description=description):
                self.assertEqual(self.classify(description)[0], "App/Portal")

        for description in (
            "The contract was signed in May",
            "The contract is signed in May",
            "The agreement was not signed in time",
            "Where is the sign-in sheet?",
        ):
            with self.subTest(description=description):
                self.assertEqual(self.classify(description)[0], "Other")

    def test_apply_is_not_read_as_app(self):
        self.assertEqual(self.classify("I want to apply for a job")[0], "Other")

    def test_portal_fault_is_not_a_connectivity_fault(self):
        self.assertEqual(
            self.classify("The portal service is down")[0], "App/Portal"
        )
        self.assertEqual(
            self.classify("I cannot access the web portal"), ("App/Portal", "Low")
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
