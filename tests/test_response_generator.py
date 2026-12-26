import re
import unittest

from modules.knowledge_base import read_guides, section_lines
from modules.response_generator import (
    ESCALATION,
    REVIEW_STATUS,
    URGENCY,
    generate_response,
)
from tests.fakes import match

# Words that would tell the customer that the fault is over.
RESOLVED = re.compile(
    r"\b(resolved|fixed|restored|repaired|solved|working again|back to normal)\b",
    re.I,
)

# Names of internal systems that a customer should never see in a draft.
INTERNAL = re.compile(
    r"\b(radius|ldap|identity provider|service account|shared secret|credentials?"
    r"|connection string|database|backend|server|upstream|vlan|serial number"
    r"|splitter|line card|uplink|core router|switch failure|network site)\b",
    re.I,
)


class TestResponseGenerator(unittest.TestCase):

    def respond(
        self,
        description="Customer reports intermittent internet connection.",
        category="Connectivity",
        priority="Medium",
        matches=None,
        **options,
    ):
        return generate_response(
            description,
            {"category": category, "priority": priority},
            [match()] if matches is None else matches,
            **options,
        )

    def test_example_ticket(self):
        response = self.respond()
        body = response["body"]

        self.assertEqual(response["status"], REVIEW_STATUS)
        self.assertEqual(response["source"], "test_guide.txt")
        self.assertIn(
            "Thank you for reporting the intermittent connectivity issue.", body
        )
        self.assertIn("1. Note when the connection drops.", body)
        self.assertIn("If the issue persists, we will escalate your case", body)

    def test_acknowledges_the_reported_issue(self):
        cases = (
            ("There is a major outage", "Connectivity", "the service outage"),
            ("The internet is slow", "Connectivity", "the slow connection"),
            ("Customer wants a refund", "Billing", "your refund request"),
            ("Customer cannot log in", "App/Portal", "the sign-in issue"),
            ("I can't sign-in", "App/Portal", "the sign-in issue"),
            ("There is no outage, just slow internet", "Connectivity",
             "the slow connection"),
            ("There is a flag on my line", "Connectivity", "the connectivity issue"),
            ("Prepaid data was billed", "Billing", "your billing query"),
            ("Something odd happened", "Other", "this issue"),
        )
        for description, category, wording in cases:
            with self.subTest(description=description):
                body = self.respond(description, category)["body"]
                self.assertIn(f"Thank you for reporting {wording}.", body)

    def test_explains_findings_without_confirming_a_cause(self):
        body = self.respond()["body"]
        self.assertIn("these possible causes: loose fibre cable or router", body)
        self.assertIn("We have not confirmed the cause yet.", body)

    def test_engineer_causes_are_left_out(self):
        self.assertNotIn("ONT fault", self.respond()["body"])

    def test_no_guide_puts_internal_causes_in_a_draft(self):
        sections = read_guides()
        self.assertGreaterEqual(len(sections), 25)

        for section in sections:
            document = section["document"]
            shared = section_lines(document, "Causes to share with the customer")
            internal = [
                cause for cause in section_lines(document, "Possible causes")
                if cause.lower() not in " ".join(shared).lower()
            ]
            # The paragraph that explains the findings to the customer.
            findings = self.respond(matches=[section])["body"].split("\n\n")[2]

            with self.subTest(title=section["title"]):
                self.assertNotRegex(findings, INTERNAL)
                self.assertIn("We have not confirmed the cause yet.", findings)
                for cause in internal:
                    self.assertNotIn(cause.lower(), findings.lower())

    def test_guide_without_shareable_causes(self):
        section = match()
        section["document"] = (
            "Issue: Sign-in fails\n\nPossible causes:\n- LDAP server down\n"
        )
        body = self.respond(matches=[section])["body"]
        self.assertNotIn("LDAP", body)
        self.assertIn("We are looking into what you reported.", body)

    def test_mentions_logs_only_when_they_are_related(self):
        self.assertNotIn("system logs", self.respond()["body"])
        self.assertIn(
            "events that may be connected",
            self.respond(related_log_events=True)["body"],
        )

    def test_priority_changes_urgency_and_escalation(self):
        for priority in URGENCY:
            with self.subTest(priority=priority):
                body = self.respond(priority=priority)["body"]
                self.assertIn(URGENCY[priority].strip(), body)
                self.assertIn(ESCALATION[priority], body)

        self.assertEqual(self.respond(priority="Unknown")["priority"], "Low")

    def test_internal_checks_are_left_out(self):
        self.assertNotIn("internal monitoring", self.respond()["body"])

    def test_no_match_asks_for_details(self):
        response = self.respond(matches=[])
        self.assertIn("not have enough information yet", response["body"])
        self.assertIn("please tell us when this started", response["body"])
        self.assertIsNone(response["source"])

    def test_customer_name(self):
        body = self.respond(customer_name="  Thandi \n")["body"]
        self.assertIn("Dear Thandi,", body)
        self.assertIn("Dear [customer name],", self.respond()["body"])

    def test_no_draft_claims_that_the_fault_is_resolved(self):
        for section in read_guides():
            for priority in URGENCY:
                with self.subTest(title=section["title"], priority=priority):
                    body = self.respond(priority=priority, matches=[section])["body"]
                    self.assertNotRegex(body, RESOLVED)

    def test_missing_description(self):
        self.assertIn("the connectivity issue", self.respond(None)["body"])


if __name__ == "__main__":
    unittest.main()
