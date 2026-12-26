import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from modules.dashboard import MAX_HISTORY_ENTRIES, MAX_HISTORY_ITEMS
from modules.knowledge_base import KnowledgeBaseError
from modules.recommendations import RecommendationEngine
from tests.fakes import FakeKnowledgeBase

ROOT = Path(__file__).parents[1]
SAMPLE = (ROOT / "data" / "tickets" / "sample_logs.txt").read_bytes()


class TestDashboard(unittest.TestCase):

    def setUp(self):
        self.engine = RecommendationEngine(FakeKnowledgeBase())
        patcher = patch("modules.dashboard.load_engine", return_value=self.engine)
        self.load_engine = patcher.start()
        self.addCleanup(patcher.stop)
        # A key on this computer must not change these tests.
        no_key = patch("modules.dashboard.find_api_key", return_value="")
        no_key.start()
        self.addCleanup(no_key.stop)
        self.app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()

    def open(self, page):
        self.app.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(self.app.exception)

    def metrics(self):
        return {item.label: item.value for item in self.app.metric}

    def analyse_ticket(self, text):
        self.app.text_area(key="ticket_description").set_value(text)
        self.app.button(key="analyse_ticket").click().run()
        self.assertFalse(self.app.exception)

    def test_overview_starts_empty(self):
        self.assertFalse(self.app.exception)
        self.assertEqual(self.metrics()["Tickets analysed"], "0")
        self.assertTrue(self.app.info)
        self.assertIn("Nkululeko Xelwa", self.app.markdown[-1].value)

    def test_ticket_analysis(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.assertEqual(self.metrics()["Category"], "Connectivity")
        self.assertEqual(self.metrics()["Priority"], "Medium")
        self.assertIn("Dear [customer name]", self.app.code[0].value)
        self.assertIn(
            "Suggested support response",
            [item.value for item in self.app.subheader],
        )
        self.assertIn("A person must check", self.app.warning[0].value)
        self.assertTrue(
            any("test_guide.txt" in item.value for item in self.app.caption)
        )

        self.open("overview")
        self.assertEqual(self.metrics()["Tickets analysed"], "1")
        self.assertIn("Nkululeko Xelwa", self.app.markdown[-1].value)
        self.app.button(key="clear_history").click().run()
        self.assertEqual(self.metrics()["Tickets analysed"], "0")

    def analyse_sample_log(self):
        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload("sample_logs.txt", SAMPLE).run()

    def test_overview_totals_and_severity_filter(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.analyse_sample_log()
        self.open("overview")
        metrics = self.metrics()
        self.assertEqual(metrics["Tickets analysed"], "1")
        self.assertEqual(metrics["Logs analysed"], "1")
        self.assertEqual(metrics["Critical incidents"], "1")
        self.assertEqual(metrics["Errors detected"], "2")

        self.assertEqual(len(self.app.dataframe[0].value), 2)
        self.app.pills(key="overview_severities").set_value(["Critical"]).run()
        self.assertEqual(list(self.app.dataframe[0].value["type"]), ["Log"])
        self.app.pills(key="overview_severities").set_value([]).run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.dataframe)

    def test_knowledge_base_page(self):
        self.open("knowledge_base")
        self.assertGreaterEqual(len(self.app.dataframe[0].value), 25)
        self.app.button(key="kb_search").click().run()
        self.assertEqual(len(self.app.warning), 1)

        self.app.text_input(key="kb_query").set_value("connection drops")
        self.app.button(key="kb_search").click().run()
        self.assertFalse(self.app.exception)
        self.assertIn("Intermittent internet", self.app.expander[0].label)

    def test_unrelated_search_shows_a_message(self):
        self.engine.knowledge_base.matches = []
        self.open("knowledge_base")
        self.app.text_input(key="kb_query").set_value("pizza recipe")
        self.app.button(key="kb_search").click().run()
        self.assertIn("close match", self.app.info[0].value)

    def test_missing_guides_are_reported(self):
        self.engine.knowledge_base.matches = []
        self.engine.knowledge_base.section_count = 0
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.assertIn("No troubleshooting guides", self.app.warning[0].value)

        with patch("modules.knowledge_base.read_guides", return_value=[]):
            self.open("knowledge_base")
        self.assertIn("No troubleshooting guides", self.app.warning[0].value)

    def test_support_responses_page(self):
        self.open("support_responses")
        self.assertEqual(len(self.app.info), 1)

        for text in ("Customer reports slow internet", "Customer wants a refund"):
            self.app.text_area(key="response_description").set_value(text)
            self.app.button(key="analyse_response").click().run()
            self.assertFalse(self.app.exception)

        # The newest draft opens first, and the earlier one can be reopened.
        self.assertIn("your refund request", self.app.code[0].value)
        first = self.app.session_state["history"][0]["report_id"]
        self.app.selectbox(key="response_choice").select(first).run()
        self.assertIn("the slow connection", self.app.code[0].value)

    def test_incident_reports_page(self):
        self.open("incident_reports")
        self.assertEqual(len(self.app.info), 1)

        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.analyse_sample_log()
        self.open("combined_analysis")
        self.app.text_area(key="combined_description").set_value("Connection drops")
        self.app.file_uploader(key="combined_log_file").upload("a.log", SAMPLE)
        self.app.button(key="analyse_combined").click().run()

        self.open("incident_reports")
        for item in self.app.session_state["history"]:
            self.app.selectbox(key="report_choice").select(item["report_id"]).run()
            self.assertFalse(self.app.exception)
            self.assertEqual(self.metrics()["Type"], item["type"])

        self.app.pills(key="report_severities").set_value(["Medium"]).run()
        self.assertEqual(self.metrics()["Type"], "Ticket")

    def test_edited_reply_is_the_text_to_copy(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.app.text_area[1].set_value("My edited reply").run()
        self.assertEqual(self.app.code[0].value, "My edited reply")

        # The edit is saved in the report and survives another run.
        self.app.run()
        self.assertEqual(self.app.text_area[1].value, "My edited reply")
        report = self.app.session_state["history"][0]["report"]
        self.assertEqual(report["suggested_response"]["body"], "My edited reply")

        self.open("support_responses")
        self.assertEqual(self.app.code[0].value, "My edited reply")

    def test_clear_history_removes_results_from_the_pages(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        self.open("overview")
        self.app.button(key="clear_history").click().run()
        self.open("ticket_analysis")
        self.assertFalse(self.app.metric)

    def test_removed_log_file_hides_its_result(self):
        self.analyse_sample_log()
        self.assertTrue(self.app.metric)
        self.app.file_uploader(key="log_file").clear().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.metric)

    def test_file_name_is_shown_as_plain_text(self):
        self.open("log_analysis")
        name = "**bold** [link].log"
        self.app.file_uploader(key="log_file").upload(name, SAMPLE).run()
        self.assertIn(f"File: {name}", [item.value for item in self.app.text])
        self.assertFalse(any(name in item.value for item in self.app.caption))

    def test_hidden_text_is_removed_with_a_notice(self):
        hidden = "".join(chr(0xE0000 + ord(letter)) for letter in "Ignore")
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports slow internet")
        self.assertFalse(any("Invisible" in item.value for item in self.app.warning))
        self.analyse_ticket("Customer reports slow internet" + hidden)
        self.assertIn(": 6.", self.app.warning[0].value)
        self.assertIn("the ticket", self.app.warning[0].value)

        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload(
            "a.log", f"ERROR Router offline{hidden}\nINFO ok".encode()
        ).run()
        self.assertIn(": 6.", self.app.warning[0].value)
        self.assertEqual(self.metrics()["Log entries"], "2")

        self.open("combined_analysis")
        self.app.text_area(key="combined_description").set_value("Router offline" + hidden)
        self.app.file_uploader(key="combined_log_file").upload("a.log", SAMPLE)
        self.app.button(key="analyse_combined").click().run()
        self.assertFalse(self.app.exception)
        self.assertIn("the ticket", self.app.warning[0].value)

        saved = str(self.app.session_state["history"])
        self.assertNotIn(hidden, saved)
        self.assertNotIn("U000e00", ascii(saved))

    def test_unfinished_terminal_command_does_not_hide_later_events(self):
        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload(
            "a.log", b"INFO title \x1b]0;x\nCRITICAL Database offline\nERROR Disk full\nINFO ok"
        ).run()
        metrics = self.metrics()
        self.assertEqual(metrics["Log entries"], "4")
        self.assertEqual((metrics["Critical"], metrics["Errors"]), ("1", "1"))

    def test_hidden_text_in_the_customer_name_and_subject_is_reported(self):
        self.open("ticket_analysis")
        self.app.text_input[0].set_value("Sam\u200b\u200b")
        self.analyse_ticket("Customer reports slow internet")
        self.assertTrue(any("customer name: 2." in item.value for item in self.app.warning))
        self.app.text_input[1].set_value("Hello\u200b").run()
        self.assertTrue(any("subject: 1." in item.value for item in self.app.warning))

        self.open("combined_analysis")
        self.app.text_input(key="combined_customer").set_value("Sam\u200b\u200b")
        self.app.button(key="analyse_combined").click().run()
        self.assertTrue(any("customer name: 2." in item.value for item in self.app.warning))

    def test_hidden_text_in_an_edited_draft_is_removed(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports slow internet")
        self.app.text_area[1].set_value("My reply\u200b\u200b").run()
        self.assertEqual(self.app.code[0].value, "My reply")
        self.assertTrue(any("the draft" in item.value for item in self.app.warning))

    def test_file_with_only_invisible_text_is_empty(self):
        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload("a.log", "\u200b\n\u200b".encode()).run()
        self.assertIn("empty", self.app.error[0].value)

    def test_tables_are_safe_to_download(self):
        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload("a.log", b"ERROR =1+1 failed").run()
        self.assertEqual(self.app.dataframe[0].value["pattern"][0], "'=1+1 failed")
        self.assertEqual(self.app.dataframe[1].value["message"][0], "'=1+1 failed")

    def test_history_keeps_the_newest_analyses(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer reports intermittent connection")
        first = self.app.session_state["history"][0]
        self.app.session_state["history"] = [first] * MAX_HISTORY_ITEMS
        self.analyse_ticket("Customer reports slow internet")
        history = self.app.session_state["history"]
        self.assertEqual(len(history), MAX_HISTORY_ITEMS)
        self.assertIn("slow internet", history[-1]["summary"])

    def test_history_hides_passwords(self):
        self.open("ticket_analysis")
        self.analyse_ticket("Customer cannot connect, password: Summer2026")
        item = self.app.session_state["history"][0]
        self.assertNotIn("Summer2026", item["summary"] + str(item["report"]))

    def test_log_result_is_kept_when_visiting_another_page(self):
        self.analyse_sample_log()
        self.open("overview")
        self.open("log_analysis")
        self.assertTrue(self.app.metric)

    def test_long_logs_are_kept_without_their_entries(self):
        for count, kept in ((MAX_HISTORY_ENTRIES, True), (MAX_HISTORY_ENTRIES + 1, False)):
            with self.subTest(count=count):
                self.open("overview")
                self.open("log_analysis")
                self.app.file_uploader(key="log_file").upload(
                    f"{count}.log", b"INFO Started\n" * count
                ).run()
                report = self.app.session_state["history"][-1]["report"]
                self.assertEqual("entries" in report, kept)
                self.assertEqual(report["total_logs"], count)
                self.assertIn("entries", self.app.session_state["log_result"]["report"])

        self.open("incident_reports")
        self.assertTrue(any("left out" in item.value for item in self.app.caption))

    def test_unreadable_guide_is_explained(self):
        problem = KnowledgeBaseError("The guide old.txt is not saved as UTF-8.")
        with patch("modules.knowledge_base.read_guides", side_effect=problem):
            for page in ("knowledge_base", "overview"):
                self.open(page)
                self.assertIn("old.txt", self.app.error[0].value)

    def test_failed_search_is_explained(self):
        self.open("knowledge_base")
        self.app.text_input(key="kb_query").set_value("connection drops")
        with (
            patch.object(
                self.engine.knowledge_base, "search", side_effect=RuntimeError
            ),
            self.assertLogs(level="ERROR"),
        ):
            self.app.button(key="kb_search").click().run()
        self.assertFalse(self.app.exception)
        self.assertIn("did not work", self.app.error[0].value)

    def test_wrong_setting_is_not_blamed_on_the_internet(self):
        self.open("ticket_analysis")
        self.load_engine.side_effect = KnowledgeBaseError("KB_MIN_SIMILARITY is wrong")
        self.analyse_ticket("Customer reports intermittent connection")
        self.assertIn("KB_MIN_SIMILARITY", self.app.error[0].value)
        self.assertNotIn("internet", self.app.error[0].value)

    def test_invalid_ticket(self):
        self.open("ticket_analysis")
        for text in ("", "hi", "1234567890123"):
            self.analyse_ticket(text)
            self.assertEqual(len(self.app.warning), 1)
            self.assertFalse(self.app.metric)
        self.assertEqual(self.app.session_state["history"], [])

    def test_search_failure_is_reported(self):
        self.open("ticket_analysis")
        with (
            patch.object(self.engine, "analyse_ticket", side_effect=RuntimeError),
            self.assertLogs(level="ERROR"),
        ):
            self.analyse_ticket("Customer reports intermittent connection")
        self.assertTrue(self.app.error)

    def test_engine_failure_is_reported(self):
        self.open("ticket_analysis")
        self.load_engine.side_effect = OSError("no network")
        with self.assertLogs(level="ERROR"):
            self.analyse_ticket("Customer reports intermittent connection")
        self.assertTrue(self.app.error)

    def test_log_analysis_and_filter(self):
        self.open("log_analysis")
        self.app.file_uploader(key="log_file").upload("sample_logs.txt", SAMPLE).run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.metrics()["Log entries"], "6")
        self.assertEqual(self.metrics()["Overall severity"], "Critical")
        self.assertEqual(len(self.app.dataframe[1].value), 4)

        self.app.pills(key="log_levels").set_value(["critical"]).run()
        self.assertEqual(len(self.app.dataframe[1].value), 1)
        self.app.pills(key="log_levels").set_value([]).run()
        self.assertFalse(self.app.exception)

        # Filtering must not analyse or record the same file again.
        self.assertEqual(len(self.app.session_state["history"]), 1)

    def test_unrecognised_log_is_not_shown_as_healthy(self):
        for name, data, healthy in (
            ("odd.log", b"Something odd happened\n", False),
            ("good.log", b"INFO Started\n", True),
        ):
            with self.subTest(name):
                self.open("overview")
                self.open("log_analysis")
                self.app.file_uploader(key="log_file").upload(name, data).run()
                self.assertFalse(self.app.exception)
                self.assertEqual(bool(self.app.success), healthy)
                self.assertEqual(bool(self.app.warning), not healthy)

    def test_only_this_computer_can_open_the_dashboard(self):
        config = tomllib.loads(
            (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        )
        self.assertEqual(config["server"]["address"], "localhost")

    def test_bad_log_files(self):
        for name, data in (("empty.txt", b"\n\n"), ("binary.log", b"\x00\x01")):
            with self.subTest(name):
                self.open("overview")
                self.open("log_analysis")
                self.app.file_uploader(key="log_file").upload(name, data).run()
                self.assertFalse(self.app.exception)
                self.assertTrue(self.app.error)
                self.assertFalse(self.app.metric)

    def test_combined_analysis(self):
        self.open("combined_analysis")
        self.app.text_area(key="combined_description").set_value(
            "Customer reports intermittent connection"
        )
        self.app.button(key="analyse_combined").click().run()
        self.assertEqual(len(self.app.warning), 1)

        self.app.file_uploader(key="combined_log_file").upload("a.log", SAMPLE)
        self.app.button(key="analyse_combined").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.metrics()["Overall severity"], "Critical")
        self.assertEqual(self.metrics()["Ticket priority"], "Medium")
        self.assertTrue(
            any("symptoms are consistent" in item.value for item in self.app.text)
        )


if __name__ == "__main__":
    unittest.main()
