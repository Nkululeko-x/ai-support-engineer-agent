import unittest

from modules.recommendations import ESCALATION_GUIDANCE, RecommendationEngine
from tests.fakes import FakeKnowledgeBase


class TestRecommendationEngine(unittest.TestCase):

    def analyse(self, description, matches=None):
        self.knowledge_base = FakeKnowledgeBase(matches)
        engine = RecommendationEngine(self.knowledge_base)
        return engine.analyse_ticket({"description": description})

    def test_result_has_every_part(self):
        result = self.analyse("Intermittent connection")
        self.assertEqual(
            set(result),
            {"classification", "recommendations", "escalation", "suggested_response"},
        )
        self.assertEqual(self.knowledge_base.queries, ["Intermittent connection"])
        self.assertEqual(result["recommendations"][0]["source"], "test_guide.txt")

    def test_escalation_follows_priority(self):
        cases = {
            "Major outage in the city": "Critical",
            "Customer has no internet": "High",
            "Connection is intermittent": "Medium",
            "Customer wants to update details": "Low",
        }
        for description, priority in cases.items():
            with self.subTest(priority=priority):
                result = self.analyse(description)
                self.assertEqual(result["classification"]["priority"], priority)
                self.assertEqual(result["escalation"], ESCALATION_GUIDANCE[priority])

    def test_no_matches(self):
        result = self.analyse("Something unusual", matches=[])
        self.assertEqual(result["recommendations"], [])
        self.assertIsNone(result["suggested_response"]["source"])

    def test_missing_description(self):
        result = RecommendationEngine(FakeKnowledgeBase([])).analyse_ticket({})
        self.assertEqual(result["classification"]["category"], "Other")

    def test_denied_outage_is_not_searched_for(self):
        knowledge_base = FakeKnowledgeBase()
        RecommendationEngine(knowledge_base).analyse_ticket(
            {"description": "There is no outage, just slow internet"}
        )
        self.assertNotIn("outage", knowledge_base.queries[0])
        self.assertIn("slow internet", knowledge_base.queries[0])


if __name__ == "__main__":
    unittest.main()
