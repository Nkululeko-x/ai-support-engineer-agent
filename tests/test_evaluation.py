import io
import unittest
from collections import Counter
from contextlib import redirect_stdout

from modules.knowledge_base import read_guides
from modules.recommendations import ESCALATION_GUIDANCE, RecommendationEngine
from modules.ticket_triage import CATEGORIES
from scripts.evaluate_tickets import (
    evaluate,
    load_tickets,
    print_report,
    summarise,
)
from tests.fakes import FakeKnowledgeBase


class TestTicketSet(unittest.TestCase):

    def setUp(self):
        self.tickets = load_tickets()

    def test_labels_are_valid(self):
        guides = {section["title"] for section in read_guides()}

        for ticket in self.tickets:
            with self.subTest(ticket=ticket["id"]):
                self.assertIn(ticket["category"], {*CATEGORIES, "Other"})
                self.assertIn(ticket["priority"], ESCALATION_GUIDANCE)
                self.assertIn(ticket["guide"], {*guides, None})

        # A new guide needs tickets too, or its accuracy is not measured.
        self.assertEqual({ticket["guide"] for ticket in self.tickets} - {None}, guides)

    def test_ids_and_descriptions_are_unique(self):
        for key in ("id", "description"):
            repeated = [
                value for value, count
                in Counter(ticket[key] for ticket in self.tickets).items()
                if count > 1
            ]
            self.assertEqual(repeated, [])


class TestScoring(unittest.TestCase):

    GUIDE = "Intermittent internet connection"

    def ticket(self, guide, category="Connectivity", priority="Medium"):
        return {
            "id": "T1",
            "description": "Customer reports intermittent internet connection",
            "category": category,
            "priority": priority,
            "guide": guide,
        }

    def score(self, tickets):
        rows = evaluate(tickets, RecommendationEngine(FakeKnowledgeBase()))
        return rows, summarise(rows)

    def test_counts_right_and_wrong_answers(self):
        _, summary = self.score([
            self.ticket(self.GUIDE),
            self.ticket("Refund request", category="Billing", priority="Critical"),
            self.ticket(None, category="Other", priority="Low"),
        ])
        self.assertEqual(summary, {
            "Correct guide first": (1, 2),
            "Correct guide in the results": (1, 2),
            "Nothing found for unrelated tickets": (0, 1),
            "Correct category for faults and requests": (1, 2),
            "Correct priority for faults and requests": (1, 2),
            "Correct category for unrelated tickets": (0, 1),
            "Correct priority for unrelated tickets": (0, 1),
        })

    def test_report_names_each_wrong_answer(self):
        rows, _ = self.score([
            self.ticket("Refund request", category="Billing"),
            self.ticket(None),
        ])
        output = io.StringIO()
        with redirect_stdout(output):
            print_report(rows)
        self.assertIn(f"guide: Refund request -> {self.GUIDE}", output.getvalue())
        self.assertIn(f"guide: nothing -> {self.GUIDE}", output.getvalue())
        self.assertIn("category: Billing -> Connectivity", output.getvalue())

    def test_empty_set(self):
        with redirect_stdout(io.StringIO()):
            print_report([])


if __name__ == "__main__":
    unittest.main()
