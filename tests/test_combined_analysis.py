import json
import unittest

from modules.combined_analysis import analyse_incident, find_connections
from modules.log_analyser import LogAnalyser
from modules.recommendations import RecommendationEngine
from tests.fakes import FakeKnowledgeBase, match


def analyse(description, lines, matches=None):
    engine = RecommendationEngine(FakeKnowledgeBase(matches))
    return analyse_incident(engine, {"description": description}, lines)


class TestCombinedAnalysis(unittest.TestCase):

    def test_related_ticket_and_log(self):
        report = analyse(
            "Customer reports an intermittent connection",
            ["ERROR Router connection failed", "ERROR Router connection failed"],
        )
        self.assertEqual(report["severity"], "High")
        self.assertEqual(report["connections"][0]["theme"], "Internet or WAN connection")
        self.assertEqual(report["connections"][0]["strength"], "Likely")
        self.assertEqual(report["suggested_reply"]["priority"], "High")
        self.assertTrue(any("occurred 2 times" in item for item in report["findings"]))
        self.assertIn("escalat", report["escalation_guidance"].lower())
        json.dumps(report)

    def test_unrelated_log_does_not_change_the_reply(self):
        report = analyse(
            "Customer wants a copy of an invoice", ["CRITICAL Kernel panic"]
        )
        self.assertEqual(report["connections"], [])
        self.assertEqual(report["severity"], "Critical")
        self.assertIn("may be unrelated", report["severity_reason"])
        self.assertEqual(report["suggested_reply"]["priority"], "Low")

    def test_warning_is_only_a_possible_connection(self):
        patterns = LogAnalyser().analyse_logs(["WARNING High latency"])["patterns"]
        connections = find_connections("Internet is slow", patterns)
        self.assertEqual([item["strength"] for item in connections], ["Possible"])

    def test_guidance_found_by_both_sources_comes_first(self):
        report = analyse("Connection drops", ["ERROR Router connection failed"])
        self.assertEqual(len(report["recommendations"]), 1)
        self.assertEqual(report["recommendations"][0]["matched_on"], "Ticket and logs")

    def test_log_guidance_is_added(self):
        class Engine(FakeKnowledgeBase):
            def search(self, query, limit=3):
                title = "Disk full" if "space" in query else "Other"
                return [match(title)]

        report = analyse_incident(
            RecommendationEngine(Engine()),
            {"description": "Portal is slow"},
            ["ERROR No space left on device"],
        )
        self.assertEqual(
            {item["title"]: item["matched_on"] for item in report["recommendations"]},
            {"Other": "Ticket", "Disk full": "Logs"},
        )

    def test_empty_log(self):
        report = analyse("Customer has no internet", [])
        self.assertEqual(report["severity"], "High")
        self.assertEqual(report["log_counts"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
