import io
import unittest
from collections import Counter
from contextlib import redirect_stdout
from unittest.mock import patch

from modules.knowledge_base import KnowledgeBase, read_guides
from modules.recommendations import ESCALATION_GUIDANCE, RecommendationEngine
from modules.ticket_examples import load_examples
from modules.ticket_triage import CATEGORIES
from scripts.evaluate_tickets import (
    TICKET_SETS,
    evaluate,
    load_tickets,
    main,
    print_report,
    summarise,
)
from tests.fakes import FakeKnowledgeBase, FakeModel, match


class TestTicketSet(unittest.TestCase):

    def setUp(self):
        self.sets = {name: load_tickets(path) for name, path in TICKET_SETS.items()}
        self.tickets = [ticket for tickets in self.sets.values() for ticket in tickets]

    def test_labels_are_valid(self):
        guides = {section["title"] for section in read_guides()}

        for ticket in self.tickets:
            with self.subTest(ticket=ticket["id"]):
                self.assertIn(ticket["category"], {*CATEGORIES, "Other"})
                self.assertIn(ticket["priority"], ESCALATION_GUIDANCE)
                self.assertIn(ticket["guide"], {*guides, None})

        # A new guide needs tickets too, or its accuracy is not measured.
        for name, tickets in self.sets.items():
            with self.subTest(ticket_set=name):
                self.assertEqual({item["guide"] for item in tickets} - {None}, guides)

    def test_later_sets_are_not_among_the_examples(self):
        learned = {item["description"].lower() for item in load_examples()}
        for ticket in [*self.sets["third"], *self.sets["fourth"]]:
            self.assertNotIn(ticket["description"].lower(), learned)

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
        knowledge_base = FakeKnowledgeBase([match(), match("Slow internet connection")])
        rows = evaluate(tickets, RecommendationEngine(knowledge_base))
        return rows, summarise(rows)

    def test_counts_right_and_wrong_answers(self):
        _, summary = self.score([
            self.ticket(self.GUIDE),
            self.ticket("Refund request", category="Billing", priority="Critical"),
            self.ticket("Slow internet connection", priority="High"),
            self.ticket(None, category="Other", priority="Low"),
        ])
        self.assertEqual(summary, {
            "Correct guide first": (1, 3),
            "Correct guide in the results": (2, 3),
            "Nothing found for unrelated tickets": (0, 1),
            "Correct category for faults and requests": (2, 3),
            "Correct priority for faults and requests": (1, 3),
            "Correct category for unrelated tickets": (0, 1),
            "Correct priority for unrelated tickets": (0, 1),
            "Critical tickets rated too low": (1, 1),
            "All tickets rated too low": (2, 4),
            "All tickets rated too high": (1, 4),
        })

    def test_report_names_each_wrong_answer(self):
        rows, _ = self.score([
            self.ticket("Refund request", category="Billing", priority="High"),
            self.ticket(None),
        ])
        output = io.StringIO()
        with redirect_stdout(output):
            print_report(rows)
        self.assertIn(f"guide: Refund request -> {self.GUIDE}", output.getvalue())
        self.assertIn(f"guide: nothing -> {self.GUIDE}", output.getvalue())
        self.assertIn("category: Billing -> Connectivity", output.getvalue())
        self.assertIn("priority: High -> Medium", output.getvalue())

    def test_command_loads_the_guides(self):
        # Without its guides, the search is empty and every ticket is a miss.
        output = io.StringIO()
        with (
            patch("modules.knowledge_base.load_model", return_value=FakeModel()),
            patch.object(
                KnowledgeBase, "load_documents", autospec=True,
                side_effect=KnowledgeBase.load_documents,
            ) as load,
            redirect_stdout(output),
        ):
            main()
        load.assert_called_once()
        self.assertIn("Correct guide first:", output.getvalue())
        self.assertNotIn("Correct guide first: 0 of", output.getvalue())

    def test_empty_set(self):
        with redirect_stdout(io.StringIO()):
            print_report([])


if __name__ == "__main__":
    unittest.main()
