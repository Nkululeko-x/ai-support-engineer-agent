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


HIDDEN = "[hidden]"

# Words that follow "token:" or "password:" in an ordinary error message.
_NOT_A_SECRET = (
    r"(?!(?:true|false|null|none|yes|no|not|is|was|has|expired|expiry|invalid|valid"
    r"|missing|required|failed|failure|incorrect|wrong|rejected|denied|unknown|empty"
    r"|mismatch|error|reset|refresh|authentication|verification|validation|cannot"
    r"|could|too|must)\b)"
)
SECRETS = (
    # user:password@ in an address
    (re.compile(r"(://[^\s/:@]{1,64}:)[^\s/@]{1,256}(?=@)"), rf"\1{HIDDEN}"),
    (
        re.compile(r"\b(authorization[\"']?\s?[:=]\s?[\"']?(?:basic|digest|token) )[^\s\"',;]+", re.I),
        rf"\1{HIDDEN}",
    ),
    (re.compile(r"\b(bearer )(?=[^\s\d]{0,200}\d)[\w.~+/=-]{8,}", re.I), rf"\1{HIDDEN}"),
    # password=..., "api_key": "...", db_password: ...
    (
        re.compile(
            r"((?:password|passwd|passcode|passphrase|pwd|secret|token|credentials?"
            r"|(?:api|access|private|secret)[ _-]?key|\b(?:pin|otp))[\"']?\s{0,3}[:=]\s{0,3})"
            r"(?:\"[^\"]+\"|'[^']+'|" + _NOT_A_SECRET + r"[^\s,;&\"']+)",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # "My password is Summer2026", but not "password is not working"
    (
        re.compile(
            r"\b((?:password|passcode|passphrase|pin|otp) is )"
            r"(?=[^\s\d]{0,64}\d)[^\s,;]{4,}",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # Well-known key formats, wherever they appear
    (
        re.compile(
            r"\b(?:A[KS]IA[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}"
            r"|sk-[\w-]{20,}|hf_\w{20,}|xox[baprs]-[\w-]{10,}|AIza[\w-]{30,}"
            r"|eyJ[\w-]{10,}\.[\w-]{10,}(?:\.[\w-]*)?)"
        ),
        HIDDEN,
    ),
    (
        re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}"),
        "[hidden email]",
    ),
)


def mask_sensitive(text):
    """Hide passwords, tokens and email addresses in log or ticket text.

    This finds common formats only, so people still have to check reports.
    """

    for pattern, replacement in SECRETS:
        text = pattern.sub(replacement, text)
    return text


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


def _safe_cell(value):
    """Stop spreadsheet programs from running log or ticket text as a formula."""

    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(("=", "+", "-", "@")):
        value = "'" + value
    return CELL_START.sub(r"\1'", value)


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
