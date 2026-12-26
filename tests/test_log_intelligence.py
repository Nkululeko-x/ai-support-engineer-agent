import time
import unittest
from pathlib import Path

from modules.log_analyser import (
    LogAnalyser,
    filter_entries,
    normalise_message,
    parse_line,
)

SAMPLE = Path(__file__).parents[1] / "data" / "tickets" / "sample_logs.txt"


class TestLevelDetection(unittest.TestCase):

    def assert_level(self, line, level, source="explicit"):
        entry = parse_line(line)
        self.assertEqual((entry["level"], entry["level_source"]), (level, source), line)

    def test_common_formats(self):
        self.assert_level("2026-12-26 09:00:00 ERROR Router failed", "error")
        self.assert_level("2026-12-26T09:00:00.123Z [error] Router failed", "error")
        self.assert_level("2026-12-26 09:00:00,123 - app - WARNING - Slow", "warning")
        self.assert_level("Dec 26 09:00:00 host app[12]: FATAL stopped", "critical")
        self.assert_level("time=1 level=warn msg=slow", "warning")
        self.assert_level("notice: configuration loaded", "info")

    def test_word_in_message_does_not_change_level(self):
        self.assert_level("2026-12-26 09:00:00 INFO No errors found", "info")
        self.assert_level("2026-12-26 09:00:00 INFO Retry after ERROR cleared", "info")
        self.assert_level("2026-12-26 09:00:00 WARNING critical path slow", "warning")

    def test_unresolved_outage_stays_critical(self):
        self.assert_level("Outage has not been resolved", "critical", "inferred")

    def test_recovery_that_did_not_work_is_a_problem(self):
        self.assert_level("Not recovered after outage", "critical", "inferred")
        self.assert_level(
            "Backup restored after error, still failing", "error", "inferred"
        )

    def test_unclear_recovery_stays_critical(self):
        for line in (
            "Outage resolved? No, still down",
            "Payments suspended until outage is resolved",
            "Waiting to hear when the outage is resolved",
            "Has the outage ended",
            "Only 2 of 40 sites restored after outage",
            "3 sites restored after outage",
            "Attempting to get service back up after outage",
        ):
            self.assert_level(line, "critical", "inferred")

    def test_new_error_words_in_harmless_lines(self):
        for line in (
            "Deadlock detection enabled", "Connection reset to default settings",
            "Battery 100% full",
        ):
            self.assert_level(line, "unclassified", "none")

    def test_nearly_full_disk_is_a_warning(self):
        self.assert_level("Disk 99% full", "warning", "inferred")
        self.assert_level("Disk 40% full", "unclassified", "none")

    def test_level_is_inferred_when_missing(self):
        self.assert_level("Connection refused by 10.0.0.1", "error", "inferred")
        self.assert_level("Kernel panic - not syncing", "critical", "inferred")
        self.assert_level("Retrying request", "warning", "inferred")

    def test_unknown_and_negated_lines_are_unclassified(self):
        self.assert_level("Hello there", "unclassified", "none")
        self.assert_level("Backup finished with 0 errors", "unclassified", "none")

    def test_labelled_levels_after_a_prefix(self):
        self.assert_level("2026-12-26 09:00:00 app[1]: error: write rejected", "error")
        self.assert_level("[core:error] [pid 12] request aborted", "error")
        self.assert_level("host kernel: warning: disk is busy", "warning")

    def test_errors_without_a_level_are_found(self):
        for line in (
            "Database error occurred",
            "ValueError: bad input",
            "java.lang.NullPointerException: null",
            "2026-12-26 09:00:00 Interface ge-0/0/1 is down",
            "Link eth0 down",
            "GigabitEthernet0/1 down",
            "BGP neighbor 10.0.0.1 Down",
            "Primary database is now down",
            "Connection reset by peer",
            "Segmentation fault in worker",
            "Certificate expired",
            "Service stopped unexpectedly",
            "Database deadlock detected",
            "Interface Gi0/1, changed state to down",
            'GET /api/pay HTTP/1.1" 500 12',
            "Bind to 0.0.0.0 failed",
            "Health check no response timeout",
            "Backup failed, no errors logged",
        ):
            with self.subTest(line=line):
                self.assert_level(line, "error", "inferred")

    def test_harmless_wording_is_not_an_error(self):
        for line in (
            "No errors found",
            "Import finished, errors: 0",
            "The run was error-free",
            "Previous errors were cleared",
            "Service shutting down for maintenance",
            "Download complete",
            "Rolling error log rotated",
            "No errors or failures found",
            "No database connection errors found",
            "Checked for errors",
            "Registered global error handlers",
            "Scan complete: error: 0",
            "Outage resolved",
            "Network service outage has been resolved",
            "Service recovered after outage",
            "No deadlock detected",
            "Interface ge-0/0/1 is up",
            'GET /api/pay HTTP/1.1" 200 500',
        ):
            with self.subTest(line=line):
                self.assert_level(line, "unclassified", "none")

    def test_level_names_used_as_ordinary_words(self):
        for line in (
            "Critical update installed successfully",
            "critical update installed successfully",
            "Critical maintenance completed",
            "Alert threshold cleared",
            "Error rate back to normal",
            "error rate is back to normal",
            "Error-free run",
            "Panic button test completed",
        ):
            with self.subTest(line=line):
                self.assert_level(line, "unclassified", "none")

        self.assert_level("Trace route to core switch failed", "error", "inferred")

    def test_real_problems_that_start_with_a_level_name(self):
        for line in (
            "Critical service stopped",
            "Critical Database stopped",
            "Critical temperature reached",
            "Critical [main] Database stopped",
            "Critical failure on db1",
            "Critical job not completed",
            "Critical job never completed",
            "Critical alarm not yet cleared",
            "Critical database stopped, failover completed",
            "Critical path service stopped",
            "Critical update failed",
            "Alert threshold exceeded",
            "Emergency stop activated",
            "Panic in worker thread",
        ):
            with self.subTest(line=line):
                self.assert_level(line, "critical")

        self.assert_level("Error connecting to db1", "error")
        self.assert_level("Error rate exceeded 5 percent", "error")

    def test_levels_in_any_case_still_count(self):
        self.assert_level("CRITICAL update service stopped", "critical")
        self.assert_level("Critical: update service stopped", "critical")
        self.assert_level("[Alert] disk check", "critical")
        self.assert_level("Error - disk check", "error")
        self.assert_level("critical database stopped", "critical")
        self.assert_level("error disk check", "error")
        self.assert_level("Warning disk nearly full", "warning")

    def test_message_and_timestamp_are_extracted(self):
        entry = parse_line("2026-12-26 09:00:00 ERROR Router failed", 7)
        self.assertEqual(entry["timestamp"], "2026-12-26 09:00:00")
        self.assertEqual(entry["message"], "Router failed")
        self.assertEqual(entry["line_number"], 7)


class TestPatterns(unittest.TestCase):

    def setUp(self):
        self.analyser = LogAnalyser()

    def test_changing_values_are_grouped(self):
        result = self.analyser.analyse_logs([
            "2026-12-26 09:00:00 ERROR Timeout from 10.0.0.1 after 30s",
            "2026-12-26 09:05:00 ERROR Timeout from 10.0.0.2 after 31s",
        ])

        self.assertEqual(len(result["patterns"]), 1)
        pattern = result["patterns"][0]
        self.assertEqual(pattern["count"], 2)
        self.assertEqual(pattern["pattern"], "Timeout from <ip> after <n>s")
        self.assertEqual(pattern["first_seen"], "2026-12-26 09:00:00")
        self.assertEqual(pattern["last_seen"], "2026-12-26 09:05:00")
        self.assertEqual(result["repeated_errors"][0]["count"], 2)

    def test_most_serious_patterns_come_first(self):
        result = self.analyser.analyse_logs([
            "WARNING Slow", "WARNING Slow", "ERROR Failed", "CRITICAL Down",
        ])
        self.assertEqual(
            [item["level"] for item in result["patterns"]],
            ["critical", "error", "warning"],
        )

    def test_different_http_codes_are_not_grouped(self):
        result = self.analyser.analyse_logs([
            "ERROR HTTP 500 from api after 31 ms",
            "ERROR HTTP 500 from api after 45 ms",
            "ERROR HTTP 404 from api after 12 ms",
            "ERROR status=503 after 9 ms",
            "ERROR status=502 after 9 ms",
        ])
        for first, second in (
            ("api returned 500", "api returned 404"),
            ("api responded 500", "api responded 404"),
            ("statusCode=500", "statusCode=404"),
            ('{"status":500}', '{"status":404}'),
        ):
            with self.subTest(first=first):
                self.assertNotEqual(normalise_message(first), normalise_message(second))
        self.assertEqual(normalise_message("returned 500 rows"), "returned <n> rows")
        self.assertEqual(
            normalise_message("Query returned 137 users then failed"),
            "Query returned <n> users then failed",
        )
        self.assertEqual(
            [item["count"] for item in result["patterns"]], [2, 1, 1, 1]
        )
        self.assertEqual(
            result["patterns"][0]["pattern"], "HTTP 500 from api after <n> ms"
        )

    def test_normalise_identifiers(self):
        self.assertEqual(
            normalise_message("Device aa:bb:cc:dd:ee:ff at 0x1F"),
            "Device <mac> at <hex>",
        )

    def test_stack_trace_stays_with_its_error(self):
        result = self.analyser.analyse_logs([
            "2026-12-26 09:00:00 ERROR Unhandled exception",
            '  File "app.py", line 3, in run',
            "    raise TimeoutError",
        ])
        self.assertEqual(result["total_logs"], 1)
        self.assertEqual(result["error_count"], 1)
        self.assertIn("raise TimeoutError", result["error_logs"][0])

    def test_long_stack_traces_are_joined_quickly_and_in_order(self):
        steps = [f"  step {number} {'x' * 80}" for number in range(40_000)]
        started = time.perf_counter()
        entries = self.analyser.parse_logs(
            ["ERROR First", *steps, "ERROR Second", "  last step"]
        )

        # Takes under a second. Adding each line to the text took far longer.
        self.assertLess(time.perf_counter() - started, 10)
        self.assertEqual(
            [entry["raw"] for entry in entries],
            ["\n".join(["ERROR First", *steps]), "ERROR Second\n  last step"],
        )

    def test_indented_problem_below_a_healthy_entry_is_counted(self):
        result = self.analyser.analyse_logs([
            "2026-12-26 09:00:00 INFO Checking services",
            "    Connection refused by db1",
            "    done",
        ])
        self.assertEqual(result["total_logs"], 2)
        self.assertEqual(result["error_count"], 1)

    def test_traceback_and_settings_are_not_split(self):
        result = self.analyser.analyse_logs([
            "ERROR Job failed",
            "Traceback (most recent call last):",
            '  File "x.py", line 3, in run',
            "    raise TimeoutError('db')",
            "TimeoutError: db",
        ])
        self.assertEqual((result["total_logs"], result["error_count"]), (3, 2))

        result = self.analyser.analyse_logs([
            "INFO Settings:", "    timeout: 30", "    retry on failure: true",
        ])
        self.assertEqual((result["total_logs"], result["error_count"]), (1, 0))


class TestFilterAndSuggestions(unittest.TestCase):

    def setUp(self):
        lines = SAMPLE.read_text(encoding="utf-8").splitlines()
        self.result = LogAnalyser().analyse_logs(lines)

    def test_sample_file_counts(self):
        counts = [
            self.result[f"{name}_count"]
            for name in ("critical", "error", "warning", "info", "unclassified")
        ]
        self.assertEqual(self.result["total_logs"], 6)
        self.assertEqual(counts, [1, 2, 1, 2, 0])

    def test_filter(self):
        entries = self.result["entries"]
        self.assertEqual(len(filter_entries(entries, ["error"])), 2)
        self.assertEqual(len(filter_entries(entries, ["Critical", "warning"])), 2)
        self.assertEqual(filter_entries(entries, []), [])

    def test_suggestions_match_events(self):
        areas = [item["area"] for item in self.result["suggestions"]]
        self.assertEqual(areas, [
            "Network outage", "Router or WAN connection", "Latency or packet loss",
        ])
        self.assertTrue(all(item["actions"] for item in self.result["suggestions"]))

    def test_authority_is_not_authentication(self):
        for line, area in (
            ("ERROR Certificate signed by unknown authority", "Certificate or TLS"),
            ("ERROR AuthService failed", "Authentication"),
            ("ERROR Unauthorised request", "Authentication"),
            ("ERROR user_auth rejected", "Authentication"),
            ("ERROR AuthFailedException", "Authentication"),
            ("ERROR preauth failed", "Authentication"),
            ("ERROR Sign-in failed for user", "Authentication"),
        ):
            with self.subTest(line=line):
                result = LogAnalyser().analyse_logs([line])
                self.assertEqual(result["suggestions"][0]["area"], area)

    def test_unknown_event_needs_manual_review(self):
        result = LogAnalyser().analyse_logs(["ERROR Flux capacitor misaligned"])
        self.assertEqual(result["suggestions"][0]["area"], "Needs manual review")

    def test_no_suggestions_for_a_healthy_log(self):
        result = LogAnalyser().analyse_logs(["INFO Started", "INFO Ready"])
        self.assertEqual(result["suggestions"], [])
        self.assertEqual(result["severity"], "Low")


class TestMalformedLogs(unittest.TestCase):

    def test_unrecognised_entries_are_not_called_healthy(self):
        result = LogAnalyser().analyse_logs(["INFO Started", "Something odd"])
        self.assertEqual(result["severity"], "Low")
        self.assertIn("Check them by hand", result["severity_reason"])

        healthy = LogAnalyser().analyse_logs(["INFO Started"])
        self.assertIn("were found", healthy["severity_reason"])

    def test_blank_and_odd_lines(self):
        result = LogAnalyser().analyse_logs(
            ["", "   ", "%%%###", "ERROR", "\t", "é漢字 🙂", "[]", "2026-12-26 09:00:00"]
        )
        self.assertEqual(result["total_logs"], 5)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["unclassified_count"], 4)

    def test_unknown_severity_labels(self):
        result = LogAnalyser().analyse_logs([
            "2026-12-26 09:00:00 BANANA Something happened",
            "2026-12-26 09:00:01 [LEVEL9] Started",
            "2026-12-26 09:00:02 BANANA Connection refused",
        ])
        self.assertEqual(result["unclassified_count"], 2)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["entries"][2]["level_source"], "inferred")

    def test_very_long_lines_are_fast(self):
        for text in (
            "server " + "1" * 200_000,
            "server 1" * 25_000,
            "ERROR " + "link " * 16_000,
            "ERROR " + "volume " * 16_000,
        ):
            started = time.perf_counter()
            LogAnalyser().analyse_logs([text])
            self.assertLess(time.perf_counter() - started, 5)

    def test_very_long_line(self):
        result = LogAnalyser().analyse_logs(["ERROR " + "x1" * 100_000])
        self.assertEqual(result["error_count"], 1)


if __name__ == "__main__":
    unittest.main()
