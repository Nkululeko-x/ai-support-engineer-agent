"""Small helpers shared by the analysis modules."""

import csv
import io
import re
import secrets
from datetime import datetime, timezone

SEVERITY_ORDER = ("Low", "Medium", "High", "Critical")

# "log in", "sign-in", "logging into" and similar, but not a visitor's "sign-in
# sheet". "Signed in" also describes contracts, so it needs "get", "stay" or "am".
SIGN_IN = (
    r"(?<!error )(?<!event )(?<!code )(?:(?:log(?:ging|ged)?|sign(?:ing)?)[ -]?in(?:s|to)?"
    r"(?! (?:sheet|book|register|the (?:technician|visitor|guest))s?\b)"
    r"|(?:get|getting|stay|am) signed[ -]in(?:to)?)"
)

DENIED_OUTAGE = re.compile(
    r"(?<!\bis there )\b(?:no|not|isn't|wasn't|without)(?: an?| any)?"
    r"(?: (?:major|complete|total|widespread|network-wide|network|service|planned"
    r"|known|reported|current))* outages?\b",
    re.I,
)


def drop_denied_outage(text):
    """Remove wording such as "no outage", which names a fault to rule it out."""

    return " ".join(DENIED_OUTAGE.sub(" ", text.replace("\u2019", "'")).split())


def utc_now():
    return datetime.now(timezone.utc)


def make_report_id(prefix):
    """Return an ID that stays unique when reports share the same second."""

    timestamp = utc_now().strftime("%Y%m%d%H%M%S")
    return f"{prefix}-{timestamp}-{secrets.token_hex(2).upper()}"


def highest_severity(*severities):
    """Return the most serious of the given severities."""

    known = [item for item in severities if item in SEVERITY_ORDER]
    return max(known, key=SEVERITY_ORDER.index, default="Low")


# Some spreadsheet settings start a new cell at a semicolon or tab, and quotes
# don't always prevent it, so a formula there needs the same protection.
CELL_START = re.compile(r"([;\t\r\n])(?=[ \"]*[=+\-@])")


def safe_cell(value):
    """Stop spreadsheet programs from running log or ticket text as a formula."""

    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(("=", "+", "-", "@")):
        value = "'" + value
    return CELL_START.sub(r"\1'", value)


def safe_rows(rows, columns):
    """Return the rows with only these columns, safe to open in a spreadsheet."""

    return [
        {key: safe_cell(row.get(key, "")) for key in columns} for row in rows
    ]


def rows_to_csv(rows, columns):
    """Convert a list of dictionaries to CSV text."""

    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(safe_rows(rows, columns))

    return buffer.getvalue()
