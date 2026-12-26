
import unittest

from modules.log_analyser import LogAnalyser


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


if __name__ == "__main__":
    unittest.main()
