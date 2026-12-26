"""Checks for text and files that users give to the dashboard."""

import codecs
import re

from modules.masking import remove_invisible

MIN_TICKET_LENGTH = 10
MAX_TICKET_LENGTH = 5000
MAX_LOG_SIZE_MB = 5
MAX_LOG_LINES = 50_000


def validate_ticket(description):
    """Return a message that explains the problem, or None if the text is usable."""

    text = description.strip()

    if not text:
        return "Enter a ticket description."

    if len(text) < MIN_TICKET_LENGTH or not re.search(r"[^\W\d_]{2}", text):
        return (
            "Describe the problem in words, using at least "
            f"{MIN_TICKET_LENGTH} characters."
        )

    if len(text) > MAX_TICKET_LENGTH:
        return f"Shorten the description to {MAX_TICKET_LENGTH:,} characters or fewer."

    return None


def read_log_file(data):
    """Decode an uploaded log file and return its lines.

    Raises ValueError with a message for the user if the file can't be used.
    """

    if len(data) > MAX_LOG_SIZE_MB * 1024 * 1024:
        raise ValueError(f"The file is larger than {MAX_LOG_SIZE_MB} MB.")

    # Windows PowerShell writes UTF-16 files when output is redirected with >.
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    elif b"\x00" in data:
        raise ValueError("This is not a text file. Upload a .txt or .log file.")
    else:
        encodings = ["utf-8-sig", "cp1252"]

    for encoding in encodings:
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(
            "The text encoding is not supported. Save the file as UTF-8 and "
            "upload it again."
        )

    lines = text.splitlines()

    if not any(remove_invisible(line)[0].strip() for line in lines):
        raise ValueError("The file is empty. Upload a file with log entries.")

    if len(lines) > MAX_LOG_LINES:
        raise ValueError(
            f"The file has more than {MAX_LOG_LINES:,} lines. Upload a shorter extract."
        )

    return lines
