import json
import time
import unittest

from modules.incident_correlator import (
    INVESTIGATION_TOPICS,
    analyse_incident,
    find_connections,
)
from modules.log_analyser import LogAnalyser
from modules.log_suggestions import RULES
from modules.recommendations import RecommendationEngine
from tests.fakes import FakeKnowledgeBase, match


def analyse(description, lines, matches=None):
    engine = RecommendationEngine(FakeKnowledgeBase(matches))
    return analyse_incident(engine, {"description": description}, lines)


class TestSyntheticIncident(unittest.TestCase):
    """The example incident from the project plan."""

    def setUp(self):
        self.report = analyse(
            "Multiple customers reporting intermittent connectivity.",
            [
                "ERROR Router connection failed",
                "ERROR Router connection failed",
                "WARNING High network latency detected",
            ],
        )

    def test_findings(self):
        self.assertEqual(self.report["correlated_findings"], [
            'Repeated error: "Router connection failed" (2 times).',
            'Single warning: "High network latency detected".',
            "Connectivity symptoms are consistent with the log evidence. This is a "
            "possible relationship. The root cause has not been proven.",
        ])

    def test_recommended_action(self):
        self.assertEqual(
            self.report["recommended_action"],
            "Investigate router connectivity and network performance. Escalate if "
            "the issue persists or affects multiple customers.",
        )

    def test_report_contents(self):
        report = self.report
        self.assertRegex(report["report_id"], r"^CIR-")
        self.assertEqual(report["severity"], "High")
        self.assertEqual(report["status"], "Open")
        self.assertEqual(report["ticket"]["category"], "Connectivity")
        self.assertEqual(report["ticket"]["priority"], "High")
        self.assertEqual(report["log_analysis"]["severity"], "High")
        self.assertEqual(
            report["log_analysis"]["repeated_errors"],
            [{"error": "Router connection failed", "count": 2}],
        )
        self.assertTrue(report["troubleshooting_recommendations"])
        self.assertTrue(report["escalation_guidance"])


class TestIncidentCorrelator(unittest.TestCase):

    def test_every_problem_area_has_a_topic(self):
        self.assertEqual(
            {rule[0] for rule in RULES}, set(INVESTIGATION_TOPICS)
        )

    def test_unrelated_events_do_not_steer_the_action(self):
        report = analyse(
            "Customer reports an intermittent connection",
            ["ERROR Router connection failed", "ERROR No space left on device"],
        )
        self.assertIn("router connectivity", report["recommended_action"])
        self.assertNotIn("storage", report["recommended_action"])

    def test_critical_events_are_always_in_the_action(self):
        report = analyse(
            "Customer reports an intermittent connection",
            ["ERROR Router connection failed", "CRITICAL Network service outage"],
        )
        self.assertEqual(
            report["recommended_action"],
            "Investigate the network outage and router connectivity. "
            "Escalate immediately.",
        )

    def test_no_relationship(self):
        report = analyse("Customer wants a copy of an invoice", ["ERROR Disk full"])
        self.assertIn(
            "No relationship was found between the ticket and the log events.",
            report["correlated_findings"],
        )
        self.assertTrue(
            report["recommended_action"].startswith("Check that the log covers")
        )

    def test_healthy_log(self):
        report = analyse("Customer has no internet", ["INFO Started"])
        self.assertIn("Follow the troubleshooting", report["recommended_action"])

    def test_long_lists_of_events_are_shortened(self):
        lines = [f"ERROR Module {name} failed" for name in "abcdefgh"]
        findings = analyse("Portal is slow", lines)["correlated_findings"]
        self.assertIn("3 more events are listed in the log analysis.", findings)

    def test_related_ticket_and_log(self):
        report = analyse(
            "Customer reports an intermittent connection",
            ["ERROR Router connection failed", "ERROR Router connection failed"],
        )
        self.assertEqual(report["severity"], "High")
        self.assertEqual(report["connections"][0]["theme"], "Internet or WAN connection")
        self.assertEqual(report["connections"][0]["follow_up"], "Check first")
        self.assertEqual(report["suggested_response"]["priority"], "High")
        self.assertIn(
            'Repeated error: "Router connection failed" (2 times).',
            report["correlated_findings"],
        )
        self.assertIn("escalat", report["escalation_guidance"].lower())
        json.dumps(report)

    def test_unrelated_log_does_not_change_the_reply(self):
        report = analyse(
            "Customer wants a copy of an invoice", ["CRITICAL Kernel panic"]
        )
        self.assertEqual(report["connections"], [])
        self.assertEqual(report["severity"], "Critical")
        self.assertIn("may be unrelated", report["severity_reason"])
        self.assertEqual(report["suggested_response"]["priority"], "Low")

    def themes(self, description, line):
        patterns = LogAnalyser().analyse_logs([line])["patterns"]
        self.assertTrue(patterns, line)
        return [item["theme"] for item in find_connections(description, patterns)]

    def test_parts_of_words_do_not_connect(self):
        for description, line in (
            ("Update the shipping address for my village", "WARNING High latency"),
            ("My design includes a flag", "ERROR Login failed"),
            ("I lost my discarded phone", "ERROR Payment transaction failed"),
            ("My SIM card is lost", "ERROR Payment transaction failed"),
            ("I cannot log in", "ERROR Error logging in database: insert failed"),
            ("My network card is faulty", "ERROR Payment transaction failed"),
            ("I cannot use the internet page", "ERROR Payment gateway declined"),
            ("My SIM-card is lost", "ERROR Payment transaction failed"),
            ("I cannot log in", "ERROR Certificate signed by unknown authority"),
        ):
            with self.subTest(description=description):
                self.assertEqual(self.themes(description, line), [])

    def test_unrelated_log_does_not_reach_the_customer(self):
        report = analyse(
            "I lost my discarded phone", ["ERROR Payment transaction failed"]
        )
        self.assertNotIn("system logs", report["suggested_response"]["body"])
        self.assertEqual(report["suggested_response"]["priority"], "Low")

    def test_word_forms_still_connect(self):
        for description, line, theme in (
            ("Connections drop", "ERROR Routers unreachable", "Internet or WAN connection"),
            ("Games are laggy", "WARNING Network congested", "Slow network or packet loss"),
            ("Logging in fails", "ERROR auth_service rejected user", "Sign-in"),
            ("Signing in fails", "ERROR Authentication failed", "Sign-in"),
            ("The apps crash", "ERROR NullPointerException", "Portal or application"),
            ("My cards were charged twice", "ERROR PaymentGateway failed", "Payment"),
            ("Service was deactivated", "ERROR Provisioning failed", "Activation"),
            ("My internet is down", "ERROR Site 12 is down", "Network outage"),
            ("We have an outage", "ERROR Core links are down", "Network outage"),
            ("I cannot log in", "ERROR AuthService failed", "Sign-in"),
            ("The VPN fails", "ERROR tunnel0 failed", "VPN"),
            ("I cannot sign-in", "ERROR Authentication failed", "Sign-in"),
            ("My log-in fails", "ERROR Authentication failed", "Sign-in"),
            ("My credit card is rejected", "ERROR Payment failed", "Payment"),
            ("The card was declined", "ERROR Payment failed", "Payment"),
            ("I cannot add my card", "ERROR Payment failed", "Payment"),
            ("I cannot sign in", "ERROR Sign-in failed for user", "Sign-in"),
            ("My log-in fails", "ERROR Log-in failed", "Sign-in"),
            ("My internet is down", "ERROR router01 failed", "Internet or WAN connection"),
        ):
            with self.subTest(description=description):
                self.assertIn(theme, self.themes(description, line))

    def test_warning_is_checked_after_errors(self):
        patterns = LogAnalyser().analyse_logs(["WARNING High latency"])["patterns"]
        connections = find_connections("Internet is slow", patterns)
        self.assertEqual([item["follow_up"] for item in connections], ["Check next"])

    def test_guidance_found_by_both_sources_comes_first(self):
        report = analyse("Connection drops", ["ERROR Router connection failed"])
        self.assertEqual(len(report["troubleshooting_recommendations"]), 1)
        self.assertEqual(report["troubleshooting_recommendations"][0]["matched_on"], "Ticket and logs")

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
            {item["title"]: item["matched_on"] for item in report["troubleshooting_recommendations"]},
            {"Other": "Ticket", "Disk full": "Logs"},
        )

    def test_very_long_event_is_fast(self):
        started = time.perf_counter()
        analyse("We have an outage", ["ERROR " + "link " * 16_000])
        self.assertLess(time.perf_counter() - started, 5)

    def test_empty_log(self):
        report = analyse("Customer has no internet", [])
        self.assertEqual(report["severity"], "High")
        self.assertEqual(report["log_analysis"]["total_logs"], 0)


if __name__ == "__main__":
    unittest.main()
