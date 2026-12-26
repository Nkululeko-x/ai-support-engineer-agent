"""Check how labelled examples improve the category and priority of a ticket."""

import json
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from modules.knowledge_base import KnowledgeBase, KnowledgeBaseError
from modules.recommendations import RecommendationEngine
from modules.ticket_examples import (
    ExamplesError,
    ExampleSorter,
    load_examples,
    split_ticket,
)
from modules.ticket_triage import (
    CATEGORIES,
    PRIORITY_MEANINGS,
    classify_ticket,
    combine_with_examples,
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
        self.assertEqual(sorter.sort("invoice refund please"), ("Billing", "Low"))
        unrelated = ExampleSorter(FakeModel(), [
            {"description": "car engine", "category": "Other", "priority": "High"},
            {"description": "line", "category": "Connectivity", "priority": "Medium"},
        ])
        self.assertEqual(unrelated.sort("car engine"), ("Other", "Low"))
        # One serious sentence counts, however much other text surrounds it.
        filler = "refund my invoice " * 40
        self.assertEqual(
            sorter.sort(f"{filler} {'whole town dark ' * 10} {filler}"),
            ("Connectivity", "Critical"),
        )
        # A text with no known words must not cause a division by zero.
        self.assertEqual(len(sorter.sort("")), 2)

    def test_every_word_of_a_long_ticket_is_in_a_part(self):
        for count in (0, 1, 40, 41, 65, 66, 200):
            words = [f"w{number}" for number in range(count)]
            parts = split_ticket(" ".join(words))
            self.assertEqual({word for part in parts for word in part.split()}, set(words))
            self.assertTrue(parts)
        self.assertEqual(split_ticket("=-_" * 50 + " line down ____"), ["line down"])

    def test_bad_example_files_are_explained(self):
        good = {"description": "a", "category": "Billing", "priority": "Low"}
        for content, message in (
            ("not json", "could not be read"),
            ("{}", "needs a description"),
            (json.dumps([{**good, "category": ""}]), "needs a description"),
            (json.dumps([{**good, "priority": "Urgent"}]), "unknown priority: Urgent"),
            (json.dumps([good]), "at least two"),
            ("[]", "at least two"),
        ):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "examples.json"
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ExamplesError, message):
                    load_examples(path)

    def test_knowledge_base_builds_the_sorter_once(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            knowledge_base = KnowledgeBase(db_path=folder, model=FakeModel())
            self.assertIsNone(knowledge_base.suggest_labels("  "))
            self.assertIsNone(knowledge_base.sorter)
            with patch(
                "modules.ticket_examples.load_examples", side_effect=ExamplesError("Bad")
            ), self.assertRaisesRegex(KnowledgeBaseError, "Bad"):
                knowledge_base.suggest_labels("line down")
            self.assertEqual(len(knowledge_base.suggest_labels("line down")), 2)
            built = knowledge_base.sorter
            knowledge_base.suggest_labels("refund")
            self.assertIs(knowledge_base.sorter, built)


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
            "Planned outage for all customers on Saturday",
            "Hi, how do I pay my bill? Thanks!",
        ):
            with self.subTest(description=description):
                self.assertEqual(
                    combine(description, ("Connectivity", "High"))[1], "Low"
                )

    def test_harmless_wording_does_not_hide_a_fault(self):
        for description in (
            "The outage is resolved but my line is dead",
            "No outage has been reported but none of our customers can connect",
            "Without an outage warning the entire town went dark",
            "There is no planned outage. All of Umhlanga is dark",
            "Our power is fine now but all of Umhlanga is dark",
            "Our whole suburb has not been working well since the storm",
            "It was working fine since January. Today nothing works",
            "None of the customers in town are working again now",
            "Please send a technician, our whole estate is dark",
            "Are you aware the entire town is without fibre",
            "Do you know the whole company is locked out of email",
            "What a joke, nothing loads for anybody in the building",
            "I want to cancel, the connection dies every hour",
            "How do I pay? The page is broken.",
            "Who do I call\nall of Umhlanga is dark",
        ):
            with self.subTest(description=description):
                self.assertTrue(reports_a_fault(description))
                self.assertEqual(
                    combine(description, ("Connectivity", "Critical"))[1], "Critical"
                )

    def test_fault_comes_before_the_bill(self):
        self.assertEqual(
            combine("My internet is down and I want my bill refunded", ("Billing", "Medium")),
            ("Connectivity", "High"),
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
        # Thirty of "hi, " once took hours, because the ending did not match.
        for unit in (
            "hi, ", "hi ", "please ", ",", "and so ", "how do i ", "no outage ",
            "is fine now ", "there is no outage in ", "a",
        ):
            for end in ("x", " my internet is down"):
                with self.subTest(unit=unit, end=end):
                    start = time.perf_counter()
                    combine((unit * 5000)[:4970] + end, ("Billing", "High"))
                    self.assertLess(time.perf_counter() - start, 2)


if __name__ == "__main__":
    unittest.main()
