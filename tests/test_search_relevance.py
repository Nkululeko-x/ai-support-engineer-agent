"""Check search quality with the real language model and labelled queries.

Skipped when the model is not on this computer. Run the dashboard once to
download it.
"""

import tempfile
import unittest

from modules.knowledge_base import MODEL_NAME, MODEL_REVISION, KnowledgeBase
from modules.recommendations import RecommendationEngine

RELEVANT = [
    ("Customer has intermittent internet connection",
     "Intermittent internet connection"),
    ("Customer reports intermittent internet connection and frequent disconnections",
     "Intermittent internet connection"),
    ("Our internet has been completely dead since this morning",
     "Customer has no internet connection"),
    ("Netflix keeps buffering and downloads take forever",
     "Slow internet connection"),
    ("I'm paying for 100 Mbps but only getting 12",
     "Slow internet connection"),
    ("The red light on my fibre box is flashing",
     "ONT loss of signal or red LOS light"),
    ("Wi-Fi does not reach my bedroom",
     "Weak Wi-Fi signal or poor wireless coverage"),
    ("My router switches itself off and on all day",
     "Router keeps restarting or freezing"),
    ("I was billed twice this month",
     "Incorrect invoice or unexpected charge"),
    ("I paid last week but my account still says overdue",
     "Payment failed or not reflected on the account"),
    ("I cancelled and want my money back",
     "Refund request"),
    ("Technician installed the line yesterday but the service is not active",
     "New service not activated"),
    ("I upgraded my package but speed is the same",
     "Package upgrade or change not applied"),
    ("I forgot my password and can't sign in to the portal",
     "Customer cannot log in to the portal"),
    ("The OTP never arrives on my phone",
     "Password reset or verification email not received"),
    ("The mobile app crashes when I open it",
     "Portal or mobile app error"),
    ("Whole neighbourhood has no service",
     "Major network outage affecting multiple customers"),
    ("Websites won't open by name but WhatsApp works",
     "DNS resolution failure"),
    ("Two computers show an IP address conflict",
     "DHCP failure or IP address conflict"),
    ("Staff can't connect to the office VPN from home",
     "VPN connection failure"),
    ("Terrible lag and high ping when gaming",
     "High latency or packet loss"),
    ("Database connection pool exhausted",
     "Database connection failure"),
    ("No space left on device /var/log",
     "Disk full or low storage space"),
    ("Upstream request timed out after 30s",
     "Request timeout or slow application response"),
    ("Browser says the certificate has expired",
     "Expired or invalid SSL certificate"),
    ("RADIUS authentication failed for multiple users",
     "Authentication service failure"),
    ("Service crashed with unhandled exception",
     "Service crash or service not running"),
]

UNRELATED = [
    "What is the weather in Durban today?",
    "Please recommend a good pizza recipe",
    "Customer requests an account information update",
    "I would like to apply for a job at your company",
    "What are your office hours?",
    "asdfgh qwerty zxcvb",
    "Can you send me directions to your shop?",
    "My printer is out of ink",
    "Who won the rugby match?",
    "I need a new office chair",
]


def load_cached_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        MODEL_NAME, revision=MODEL_REVISION, local_files_only=True
    )


class TestSearchRelevance(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            model = load_cached_model()
        except Exception as error:
            raise unittest.SkipTest(f"Language model not available: {error}")

        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.knowledge_base = KnowledgeBase(db_path=folder.name, model=model)
        cls.knowledge_base.load_documents()

    def test_relevant_queries(self):
        misses = []

        for query, expected in RELEVANT:
            results = self.knowledge_base.search(query)
            if not results or results[0]["title"] != expected:
                misses.append((query, results[0]["title"] if results else None))

        accuracy = 1 - len(misses) / len(RELEVANT)
        print(f"\nFirst result correct: {accuracy:.0%}. Misses: {misses}")
        self.assertGreaterEqual(accuracy, 0.85, misses)

    def test_unrelated_queries_return_nothing(self):
        for query in UNRELATED:
            with self.subTest(query=query):
                self.assertEqual(self.knowledge_base.search(query), [])

    def test_new_wording_is_sorted(self):
        # The full measurement is scripts/evaluate_tickets.py. These are clear cases.
        engine = RecommendationEngine(self.knowledge_base)
        cases = [
            ("Every home in our suburb lost its internet an hour ago",
             "Connectivity", "Critical"),
            ("Multiple customers are reporting intermittent internet connectivity",
             "Connectivity", "High"),
            ("Customer reports intermittent internet connection and frequent "
             "disconnections.", "Connectivity", "Medium"),
            ("There are no outages affecting all customers", "Connectivity", "Low"),
            ("My phone won't charge", "Other", "Low"),
            ("My internet is down", "Connectivity", "High"),
            ("The app shows an error when I open my profile", "App/Portal", "Medium"),
            ("You took the money off my card two times", "Billing", "Medium"),
            ("How do I change my wifi password?", "Hardware/Router", "Low"),
            ("Please recommend a good pizza recipe", "Other", "Low"),
        ]
        for description, category, priority in cases:
            with self.subTest(description=description):
                result = engine.analyse_ticket({"description": description})
                found = result["classification"]
                self.assertEqual(
                    (found["category"], found["priority"]), (category, priority)
                )


if __name__ == "__main__":
    unittest.main()
