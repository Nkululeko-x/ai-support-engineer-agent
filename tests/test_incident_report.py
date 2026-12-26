import contextlib
import io
import json
import unittest

from modules.incident_report import display_incident_report, generate_incident_report
from modules.utils import highest_severity, make_report_id, rows_to_csv
from tests.fakes import match


class TestIncidentReport(unittest.TestCase):

    def setUp(self):
        self.report = generate_incident_report(
            {"description": "Connection drops"},
            {
                "category": "Connectivity",
                "priority": "Medium",
                "classification_method": "Rule-based",
            },
            [match()],
            "Monitor the issue.",
            {"body": "Draft"},
        )

    def test_report_contents(self):
        self.assertRegex(self.report["report_id"], r"^INC-\d{14}-[0-9A-F]{4}$")
        self.assertEqual(self.report["priority"], "Medium")
        self.assertEqual(self.report["status"], "Open")
        self.assertEqual(
            self.report["recommendation_sources"][0]["source"], "test_guide.txt"
        )
        self.assertEqual(len(self.report["troubleshooting_recommendations"]), 1)

    def test_report_can_be_saved_as_json(self):
        self.assertEqual(json.loads(json.dumps(self.report)), self.report)

    def test_missing_values_become_unknown(self):
        report = generate_incident_report({}, {}, [], "None")
        self.assertEqual(report["category"], "Unknown")
        self.assertEqual(report["incident_description"], "")

    def test_display(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            display_incident_report(self.report)
        self.assertIn("TECHNICAL INCIDENT REPORT", output.getvalue())


class TestUtils(unittest.TestCase):

    def test_report_ids_differ_within_one_second(self):
        self.assertGreater(len({make_report_id("INC") for _ in range(20)}), 1)

    def test_highest_severity(self):
        self.assertEqual(highest_severity("Low", "Critical", "High"), "Critical")
        self.assertEqual(highest_severity("Unknown"), "Low")

    def test_csv_blocks_formulas_and_quotes_values(self):
        csv_text = rows_to_csv(
            [{"message": "=1+1", "extra": 1}, {"message": 'a,"b"'}], ["message"]
        )
        self.assertEqual(csv_text, 'message\n\'=1+1\n"a,""b"""\n')

    def test_csv_blocks_formulas_after_other_separators(self):
        # Spreadsheet programs in some regions split cells at semicolons.
        for text, expected in (
            ("note;=1+1", "note;'=1+1"),
            ("note; @x;+1", "note;' @x;'+1"),
            ("note\t-1", "note\t'-1"),
            ("a=1; b=2", "a=1; b=2"),
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    rows_to_csv([{"message": text}], ["message"]),
                    f"message\n{expected}\n",
                )

        quoted = rows_to_csv([{"message": 'note;"=1+1"'}], ["message"])
        self.assertEqual(quoted, 'message\n"note;\'""=1+1"""\n')


if __name__ == "__main__":
    unittest.main()
