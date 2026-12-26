import unittest

from modules.validation import (
    MAX_LOG_LINES,
    MAX_LOG_SIZE_MB,
    MAX_TICKET_LENGTH,
    read_log_file,
    validate_ticket,
)


class TestTicketValidation(unittest.TestCase):

    def test_usable_text(self):
        self.assertIsNone(validate_ticket("Customer has no internet"))
        self.assertIsNone(validate_ticket("Интернет не работает"))

    def test_unusable_text(self):
        for text in ("", "   \n", "help", "1234567890 !!", "x" * (MAX_TICKET_LENGTH + 1)):
            self.assertIsNotNone(validate_ticket(text), text[:20])


class TestLogFiles(unittest.TestCase):

    def test_encodings(self):
        text = "ERROR Café offline\nINFO ok"
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
            with self.subTest(encoding=encoding):
                self.assertEqual(
                    read_log_file(text.encode(encoding)), text.splitlines()
                )

    def test_windows_line_endings(self):
        self.assertEqual(read_log_file(b"INFO a\r\nINFO b\r\n"), ["INFO a", "INFO b"])

    def test_rejected_files(self):
        cases = {
            "empty": b"",
            "blank lines": b"\n  \n\t\n",
            "binary": b"PK\x03\x04\x00\x00",
            "broken utf-16": b"\xff\xfeA",
            "too large": b"x" * (MAX_LOG_SIZE_MB * 1024 * 1024 + 1),
            "too many lines": b"x\n" * (MAX_LOG_LINES + 1),
        }
        for name, data in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                read_log_file(data)


if __name__ == "__main__":
    unittest.main()
