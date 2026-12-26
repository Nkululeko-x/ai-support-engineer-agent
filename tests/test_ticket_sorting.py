"""Check how the best guide improves the category and priority of a ticket."""

import json
import time
import unittest
from pathlib import Path

from modules.knowledge_base import read_guides
from modules.ticket_triage import (
    CATEGORIES,
    PRIORITY_MEANINGS,
    classify_ticket,
    guide_field,
    is_only_a_request,
    refine_classification,
)

GUIDES = {section["title"]: section for section in read_guides()}
OUTAGE = "Major network outage affecting multiple customers"
NO_INTERNET = "Customer has no internet connection"
INTERMITTENT = "Intermittent internet connection"
WEAK_WIFI = "Weak Wi-Fi signal or poor wireless coverage"
LOGIN = "Customer cannot log in to the portal"
APP_ERROR = "Portal or mobile app error"
NOT_ACTIVE = "New service not activated"
REFUND = "Refund request"
INVOICE = "Incorrect invoice or unexpected charge"


def sort(description, guide=None):
    matches = [GUIDES[guide]] if guide else []
    return refine_classification(
        classify_ticket({"description": description}), matches
    )


class TestGuideFields(unittest.TestCase):

    def test_every_guide_has_a_category_and_usual_priority(self):
        for title, section in GUIDES.items():
            with self.subTest(guide=title):
                self.assertIn(guide_field(section["document"], "Category"), CATEGORIES)
                self.assertIn(
                    guide_field(section["document"], "Usual priority"),
                    PRIORITY_MEANINGS,
                )

    def test_guide_without_the_fields_changes_nothing(self):
        before = classify_ticket({"description": "Please write down my new address"})
        after = refine_classification(before, [{"document": "Issue: Something"}])
        self.assertEqual(after, before)

    def test_unknown_values_are_ignored(self):
        document = "Issue: X\nCategory: Nonsense\nUsual priority: Urgent"
        result = refine_classification(
            classify_ticket({"description": "Hello"}), [{"document": document}]
        )
        self.assertEqual((result["category"], result["priority"]), ("Other", "Low"))


class TestSorting(unittest.TestCase):

    def check(self, cases):
        for description, guide, category, priority in cases:
            with self.subTest(description=description):
                result = sort(description, guide)
                self.assertEqual(
                    (result["category"], result["priority"]), (category, priority)
                )

    def test_guide_supplies_what_the_keywords_miss(self):
        result = sort("You billed me twice", INVOICE)
        self.assertEqual(result["priority"], "Medium")
        self.assertEqual(result["classification_method"], "Search and rules")
        self.assertEqual(
            sort("You billed me twice")["classification_method"], "Rule-based"
        )

    def test_critical_needs_many_people(self):
        self.check([
            ("My wifi is down", OUTAGE, "Hardware/Router", "Medium"),
            ("Our business is offline", OUTAGE, "Connectivity", "High"),
            ("Everybody in our complex lost internet", OUTAGE, "Connectivity", "Critical"),
            ("Looks like 400 homes have no service", OUTAGE, "Connectivity", "Critical"),
            ("My neighbours all have internet but I have nothing, the line is dead",
             OUTAGE, "Connectivity", "High"),
            ("The outage was resolved for my neighbours, we are offline",
             OUTAGE, "Connectivity", "High"),
        ])

    def test_poor_service_for_many_people_is_high(self):
        self.check([
            ("Multiple customers reporting intermittent internet connectivity",
             INTERMITTENT, "Connectivity", "High"),
            ("Several customers say the internet is very slow",
             "Slow internet connection", "Connectivity", "High"),
        ])

    def test_system_that_everyone_needs_is_critical(self):
        self.check([
            ("Nobody can log in to the portal", LOGIN, "App/Portal", "Critical"),
            ("I can't log in to the portal", LOGIN, "App/Portal", "Medium"),
            ("All our users get an error page when they open the portal",
             APP_ERROR, "App/Portal", "Critical"),
        ])

    def test_requests_and_denied_outages_stay_low(self):
        self.check([
            ("Question about my bill", INVOICE, "Billing", "Low"),
            ("How do I change the name of my wifi network?",
             WEAK_WIFI, "Hardware/Router", "Low"),
            ("Planned outage for all customers on Saturday", OUTAGE,
             "Connectivity", "Low"),
            ("There are no outages affecting all customers", OUTAGE,
             "Connectivity", "Low"),
            ("My internet was off this morning but it is fine now", NO_INTERNET,
             "Connectivity", "Low"),
        ])

    def test_fault_comes_before_the_bill_or_the_order(self):
        self.check([
            ("My internet is down and my bill shows a charge", INVOICE,
             "Connectivity", "High"),
            ("I have been without service since Monday", NOT_ACTIVE,
             "Connectivity", "High"),
            ("Refund for the outage that affected all customers last month",
             REFUND, "Billing", "Medium"),
        ])

    def test_core_network_and_servers_are_not_home_routers(self):
        self.check([
            ("Core router in Pinetown is unreachable and the whole region has dropped",
             WEAK_WIFI, "Connectivity", "Critical"),
            ("nginx keeps restarting on web-03", "Router keeps restarting or freezing",
             "App/Portal", "High"),
        ])

    def test_words_that_only_look_like_a_telecoms_fault(self):
        self.check([
            ("My phone won't charge", INVOICE, "Other", "Low"),
            ("I cannot access the internet banking", NO_INTERNET, "Other", "Low"),
        ])

    def test_request_is_not_mixed_with_a_fault(self):
        self.assertTrue(is_only_a_request("hi, how do i pay my bill? thanks!"))
        self.assertFalse(is_only_a_request("how do i pay? the page is broken."))
        self.assertFalse(is_only_a_request(""))

    def test_long_repeated_text_is_quick(self):
        for unit in ("r 1 ", "customers ", "1 000 ", "hi ", "takes a ", "neighbours "):
            with self.subTest(unit=unit):
                start = time.perf_counter()
                sort((unit * 5000)[:5000], OUTAGE)
                self.assertLess(time.perf_counter() - start, 3)


class TestPracticeSet(unittest.TestCase):

    def test_labels_are_valid(self):
        path = Path(__file__).parent.parent / "data/evaluation/practice_extra.json"
        tickets = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len({ticket["id"] for ticket in tickets}), len(tickets))
        for ticket in tickets:
            self.assertIn(ticket["category"], {*CATEGORIES, "Other"})
            self.assertIn(ticket["priority"], PRIORITY_MEANINGS)


if __name__ == "__main__":
    unittest.main()
