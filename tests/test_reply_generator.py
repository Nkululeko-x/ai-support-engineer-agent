import unittest

from modules.reply_generator import OPENINGS, REVIEW_STATUS, generate_reply
from tests.fakes import match


class TestReplyGenerator(unittest.TestCase):

    def reply(self, priority="Medium", matches=None, name=""):
        return generate_reply(
            {"category": "Connectivity", "priority": priority},
            [match()] if matches is None else matches,
            name,
        )

    def test_reply_is_a_draft_with_customer_steps(self):
        reply = self.reply()
        self.assertEqual(reply["status"], REVIEW_STATUS)
        self.assertIn("1. Note when the connection drops.", reply["body"])
        self.assertEqual(reply["source"], "test_guide.txt")

    def test_internal_checks_are_left_out(self):
        self.assertNotIn("internal monitoring", self.reply()["body"])

    def test_tone_follows_priority(self):
        for priority, opening in OPENINGS.items():
            self.assertIn(opening, self.reply(priority)["body"])

        self.assertEqual(self.reply("Unknown")["priority"], "Low")

    def test_no_match_asks_for_details(self):
        reply = self.reply(matches=[])
        self.assertIn("please tell us when this started", reply["body"])
        self.assertIsNone(reply["source"])

    def test_customer_name(self):
        self.assertIn("Dear Thandi,", self.reply(name="  Thandi \n")["body"])
        self.assertIn("Dear [customer name],", self.reply()["body"])


if __name__ == "__main__":
    unittest.main()
