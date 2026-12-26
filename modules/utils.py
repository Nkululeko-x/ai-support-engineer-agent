"""Small helpers shared by the analysis modules."""

import csv
import io
import secrets
from datetime import datetime, timezone

SEVERITY_ORDER = ("Low", "Medium", "High", "Critical")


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


def _safe_cell(value):
    """Stop spreadsheet programs from running log or ticket text as a formula."""

    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def rows_to_csv(rows, columns):
    """Convert a list of dictionaries to CSV text."""

    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n"
    )
    writer.writeheader()

    for row in rows:
        writer.writerow({key: _safe_cell(row.get(key, "")) for key in columns})

    return buffer.getvalue()
