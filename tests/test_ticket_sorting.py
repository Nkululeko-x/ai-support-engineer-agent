"""Check how labelled examples improve the category and priority of a ticket."""

import time
import unittest
from collections import Counter

from modules.recommendations import RecommendationEngine
from modules.ticket_examples import ExampleSorter, load_examples
from modules.ticket_triage import (
    CATEGORIES,
    PRIORITY_MEANINGS,
    classify_ticket,
    combine_with_examples,
    is_only_a_request,
    reports_a_fault,
)
from tests.fakes import FakeKnowledgeBase, FakeModel


def combine(description, suggestion):
    result = combine_with_examples(
        classify_ticket({"description": description}), suggestion
    )
    return result["category"], result["priority"]


class TestExamples(unittest.TestCase):

    def test_labels_are_valid_and_descriptions_unique(self):
        examples = load_examples()
        for item in examples:
            with self.subTest(description=item["description"]):
                self.assertEqual(set(item), {"description", "category", "priority"})
                self.assertIn(item["category"], {*CATEGORIES, "Other"})
                self.assertIn(item["priority"], PRIORITY_MEANINGS)
        repeated = Counter(item["description"].lower() for item in examples)
        self.assertEqual([text for text, count in repeated.items() if count > 1], [])

    def test_sorter_learns_from_examples(self):
        sorter = ExampleSorter(FakeModel(), [
            {"description": "refund my invoice", "category": "Billing", "priority": "Low"},
            {"description": "whole town dark", "category": "Connectivity",
             "priority": "Critical"},
        ])
        self.assertEqual(sorter.sort(["invoice refund please"]), ("Billing", "Low"))
        self.assertEqual(
            sorter.sort(["the town is dark", "dark town"]), ("Connectivity", "Critical")
        )
        # A text with no known words must not cause a division by zero.
        self.assertEqual(len(sorter.sort([""])), 2)


class TestCombining(unittest.TestCase):

    def test_examples_supply_what_the_keywords_miss(self):
        self.assertEqual(
            combine("Umhlanga is dark", ("Connectivity", "Critical")),
            ("Connectivity", "Critical"),
        )

    def test_higher_priority_wins(self):
        self.assertEqual(
            combine("My internet is down", ("Connectivity", "Medium")),
            ("Connectivity", "High"),
        )

    def test_question_or_solved_problem_is_not_raised(self):
        for description in (
            "How do I change my wifi password?",
            "Will there be maintenance this weekend?",
            "The outage has been resolved, thank you",
            "My internet was off this morning but it is fine now",
            "There are no outages affecting all customers",
        ):
            with self.subTest(description=description):
                self.assertEqual(
                    combine(description, ("Connectivity", "High"))[1], "Low"
                )

    def test_a_current_fault_is_recognised(self):
        self.assertTrue(reports_a_fault("the outage is resolved but my line is dead"))
        self.assertFalse(reports_a_fault("the outage has been resolved, thank you"))

    def test_request_is_not_mixed_with_a_fault(self):
        self.assertTrue(is_only_a_request("hi, how do i pay my bill? thanks!"))
        self.assertFalse(is_only_a_request("how do i pay? the page is broken."))
        self.assertFalse(is_only_a_request(""))

    def test_unrelated_ticket_is_raised_only_for_a_critical_match(self):
        self.assertEqual(combine("My car won't start", ("Other", "High"))[1], "Low")
        self.assertEqual(
            combine("It has gone dark", ("Other", "Critical"))[1], "Critical"
        )

    def test_no_suggestion_keeps_the_rules(self):
        result = combine_with_examples(classify_ticket({"description": ""}), None)
        self.assertEqual(result["classification_method"], "Rule-based")

    def test_engine_uses_the_suggestion_everywhere(self):
        engine = RecommendationEngine(
            FakeKnowledgeBase(labels=("Connectivity", "Critical"))
        )
        result = engine.analyse_ticket({"description": "Umhlanga is dark"})
        self.assertEqual(result["classification"]["priority"], "Critical")
        self.assertEqual(
            result["classification"]["classification_method"], "Rules and examples"
        )
        self.assertIn("Escalate immediately", result["escalation"])

    def test_long_repeated_text_is_quick(self):
        for unit in ("hi ", "takes a ", "please, ", "how do i ", "is fine ", "a"):
            with self.subTest(unit=unit):
                start = time.perf_counter()
                combine((unit * 5000)[:5000], ("Billing", "High"))
                self.assertLess(time.perf_counter() - start, 3)


if __name__ == "__main__":
    unittest.main()
