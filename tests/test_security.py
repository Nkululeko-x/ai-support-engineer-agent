import importlib.util
import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from modules.incident_report import generate_incident_report
from modules.knowledge_base import MODEL_REVISION, load_model
from modules.log_analyser import LogAnalyser
from modules.utils import mask_sensitive

ROOT = Path(__file__).parents[1]


def load_vulnerability_check():
    path = ROOT / ".github" / "scripts" / "check_vulnerabilities.py"
    spec = importlib.util.spec_from_file_location("check_vulnerabilities", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestMasking(unittest.TestCase):

    def test_hides_sensitive_values(self):
        # Built from parts, so that scanners don't mistake them for real keys.
        for text, secret in (
            ("Login failed password=Summer2026! user=7", "Summer2026!"),
            ('{"api_key": "abc def", "id": 4}', "abc def"),
            ("DB_PASSWORD: hunter two", "hunter"),
            ("userToken='a;b'", "a;b"),
            ("My password is Summer2026", "Summer2026"),
            ("PIN: 4821", "4821"),
            ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
            ("sent Bearer abcdef123456 to host", "abcdef123456"),
            ("postgres://app:s3cret@db1/main", "s3cret"),
            ("key " + "ghp_" + "a1" * 15 + " used", "a1a1"),
            ("key " + "AKIA" + "Z" * 16 + " used", "ZZZZ"),
            ("Mail to jane.doe+x@example.co.uk bounced", "jane"),
        ):
            with self.subTest(text=text):
                masked = mask_sensitive(text)
                self.assertNotIn(secret, masked)
                self.assertIn("[hidden", masked)
                self.assertEqual(mask_sensitive(masked), masked)

    def test_keeps_ordinary_text(self):
        for text in (
            "Customer forgot their password and cannot log in",
            "Password is not working since 2 May",
            "ERROR token: invalid signature",
            "ERROR Password: expired",
            "ERROR Timeout from 10.0.0.1:8080 to aa:bb:cc:dd:ee:ff",
            "Standard bearer certificate missing",
            "GET https://example.com:443/path@2 returned 500",
        ):
            with self.subTest(text=text):
                self.assertEqual(mask_sensitive(text), text)

    def test_log_report_contains_no_secret(self):
        report = LogAnalyser().analyse_logs([
            "ERROR Login failed for jane@example.com password=Summer2026",
            "  retry with token: abc123secret",
        ])
        text = json.dumps(report)
        for secret in ("Summer2026", "jane@", "abc123secret"):
            self.assertNotIn(secret, text)
        self.assertEqual(report["error_count"], 1)

    def test_ticket_report_contains_no_secret(self):
        report = generate_incident_report(
            {"description": "Cannot log in, password: Summer2026"}, {}, [], ""
        )
        self.assertEqual(
            report["incident_description"], "Cannot log in, password: [hidden]"
        )

    def test_long_text_is_masked_quickly(self):
        for part in ("a", "a@", "a.", "password=", "token:\"", "://a:", "bearer ", "eyJa"):
            with self.subTest(part=part):
                started = time.perf_counter()
                mask_sensitive(part * (200_000 // len(part)))
                self.assertLess(time.perf_counter() - started, 5)


class TestSecuritySettings(unittest.TestCase):

    def test_model_version_is_pinned(self):
        with patch("sentence_transformers.SentenceTransformer") as model:
            model.side_effect = [OSError("not downloaded"), "model"]
            self.assertEqual(load_model(), "model")
        for call in model.call_args_list:
            self.assertEqual(call.kwargs["revision"], MODEL_REVISION)

    def test_dashboard_settings(self):
        import tomllib

        config = tomllib.loads(
            (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        )
        self.assertEqual(config["server"]["address"], "localhost")
        self.assertEqual(config["client"]["showErrorDetails"], "none")

    def test_vulnerability_check(self):
        check = load_vulnerability_check()

        def problems(name, item_id, fixes=()):
            return check.find_problems({"dependencies": [{
                "name": name,
                "vulns": [{
                    "id": "PYSEC-1", "aliases": [item_id], "fix_versions": list(fixes)
                }],
            }]})

        self.assertEqual(problems("pillow", "CVE-2026-137940"), [])
        self.assertIn("fixed in 14", problems("pillow", "CVE-2026-137940", ["14"])[0])
        self.assertIn("new", problems("pillow", "CVE-2027-1")[0])
        self.assertIn("new", problems("numpy", "CVE-2026-137940")[0])


if __name__ == "__main__":
    unittest.main()
