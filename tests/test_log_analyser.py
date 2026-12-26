
import unittest

from modules.log_analyser import LogAnalyser, filter_entries


class TestLogAnalyser(unittest.TestCase):

    def setUp(self):
        self.analyser = LogAnalyser()

    def test_detects_critical_logs(self):
        logs = [
            "2026-12-26 09:00:00 CRITICAL Network outage detected"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(result["critical_count"], 1)
        self.assertEqual(result["severity"], "Critical")

    def test_detects_errors(self):
        logs = [
            "2026-12-26 09:00:00 ERROR Router connection failed"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["severity"], "High")

    def test_detects_warnings(self):
        logs = [
            "2026-12-26 09:00:00 WARNING High latency detected"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(result["warning_count"], 1)
        self.assertEqual(result["severity"], "Medium")

    def test_detects_info_logs(self):
        logs = [
            "2026-12-26 09:00:00 INFO Monitoring started"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(result["info_count"], 1)
        self.assertEqual(result["severity"], "Low")

    def test_detects_repeated_errors(self):
        logs = [
            "2026-12-26 09:00:00 ERROR Router connection failed",
            "2026-12-26 09:00:30 ERROR Router connection failed"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(len(result["repeated_errors"]), 1)
        self.assertEqual(
            result["repeated_errors"][0]["error"],
            "Router connection failed"
        )
        self.assertEqual(
            result["repeated_errors"][0]["count"],
            2
        )

    def test_counts_total_logs(self):
        logs = [
            "2026-12-26 09:00:00 INFO Monitoring started",
            "2026-12-26 09:01:00 WARNING High latency",
            "2026-12-26 09:02:00 ERROR Connection failed"
        ]

        result = self.analyser.analyse_logs(logs)

        self.assertEqual(result["total_logs"], 3)

    def test_empty_logs(self):
        result = self.analyser.analyse_logs([])

        self.assertEqual(result["total_logs"], 0)
        self.assertEqual(result["severity"], "Low")

    def suggestion_for(self, line):
        return self.analyser.analyse_logs([line])["suggestions"][0]

    def test_identifies_failure_types(self):
        cases = {
            "ERROR Router connection failed": "Network",
            "ERROR Could not resolve host mail.example.com": "Network",
            "ERROR RADIUS authentication failed for user": "Authentication",
            "ERROR Unhandled exception in billing service": "Application",
            "ERROR Could not connect to database": "Database",
            "ERROR No space left on device": "Infrastructure",
            "ERROR Flux capacitor misaligned": "Unknown",
        }

        for line, failure_type in cases.items():
            with self.subTest(line=line):
                self.assertEqual(
                    self.suggestion_for(line)["failure_type"], failure_type
                )

    def test_repeated_router_failures_suggest_network_checks(self):
        logs = [
            "2026-12-26 09:00:00 ERROR Router connection failed",
            "2026-12-26 09:00:30 ERROR Router connection failed"
        ]

        result = self.analyser.analyse_logs(logs)
        suggestion = result["suggestions"][0]
        actions = " ".join(suggestion["actions"]).lower()

        self.assertEqual(suggestion["event_count"], 2)

        for topic in ("connectivity", "device status", "network monitoring"):
            self.assertIn(topic, actions)

    def test_identifies_recurring_pattern_with_changing_values(self):
        result = self.analyser.analyse_logs([
            "2026-12-26 09:00:00 ERROR Timeout from 10.0.0.1",
            "2026-12-26 09:01:00 ERROR Timeout from 10.0.0.2"
        ])

        self.assertEqual(result["patterns"][0]["count"], 2)

    def test_filters_logs_by_severity(self):
        result = self.analyser.analyse_logs([
            "INFO Started", "WARNING Slow", "ERROR Failed", "CRITICAL Down"
        ])

        for level in ("critical", "error", "warning", "info"):
            with self.subTest(level=level):
                entries = filter_entries(result["entries"], [level])
                self.assertEqual([item["level"] for item in entries], [level])

    def test_info_message_about_errors_is_not_an_error(self):
        result = self.analyser.analyse_logs(["INFO No errors found"])

        self.assertEqual(result["error_count"], 0)
        self.assertEqual(result["info_count"], 1)


if __name__ == "__main__":
    unittest.main()
