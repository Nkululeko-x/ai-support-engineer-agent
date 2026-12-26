import re

from modules.log_suggestions import suggest_fixes
from modules.masking import HIDDEN, mask_for_level, mask_lines, remove_invisible
from modules.utils import make_report_id, utc_now

# Longer lines are cut. Real entries are far shorter, and a crafted line of several
# megabytes could otherwise keep the app busy for hours.
MAX_LINE_LENGTH = 10_000
CUT = " [line shortened]"

LEVELS = ("critical", "error", "warning", "info", "unclassified")

LEVEL_NAMES = {
    "CRITICAL": "critical",
    "CRIT": "critical",
    "FATAL": "critical",
    "EMERGENCY": "critical",
    "EMERG": "critical",
    "PANIC": "critical",
    "ALERT": "critical",
    "ERROR": "error",
    "ERR": "error",
    "SEVERE": "error",
    "WARNING": "warning",
    "WARN": "warning",
    "NOTICE": "info",
    "INFO": "info",
    "DEBUG": "info",
    "TRACE": "info",
}

_NAMES = "|".join(sorted(LEVEL_NAMES, key=len, reverse=True))

TIMESTAMP = re.compile(
    r"^\[?(?P<timestamp>"
    r"\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?"
    r"(?:Z|[+-]\d{2}:?\d{2})?"
    r"|[A-Z][a-z]{2}\s+\d{1,2} \d{2}:\d{2}:\d{2}"
    r")\]?\s*"
)

# A level in any letter case counts when it is where a level belongs: at the
# start of the entry, in brackets, as level=error, or as a label such as
# "app[1]: error: ...". Elsewhere it must be in capitals, so that "No errors
# found" is not read as an error.
LEADING_LEVEL = re.compile(rf"^[\[(<]?(?P<level>{_NAMES})\b[\])>]?[:\s|-]*", re.I)
TAGGED_LEVEL = re.compile(
    rf"[\[(<](?:[\w.-]+:)?(?P<a>{_NAMES})[\])>][:\s|-]*"
    rf"|(?<=[:\]|] )(?P<c>{_NAMES}):(?!\s*(?:0|none)\s*(?:$|[,;]))\s*"
    rf"|\b(?:level|severity)[=:]\s*\"?(?P<b>{_NAMES})\b\"?[,\s]*",
    re.I,
)
CAPITAL_LEVEL = re.compile(rf"\b(?P<level>{_NAMES})\b[:\s|-]*")

# These level names are also ordinary words, as in "Critical update installed".
# In capitals or set apart, as in "Critical: ...", they are always a level.
# Otherwise only the harmless wording below is excluded, because missing a real
# critical event is worse than reporting one too many.
ORDINARY_WORDS = {"critical", "alert", "emergency", "panic", "error", "severe", "trace"}
SET_APART = re.compile(r"[\[\]()<>:|]|\s-")
ORDINARY_PHRASES = re.compile(
    r"(critical ((security )?updates?|patch(es)?|path|section)|alert (thresholds?|rules?)"
    r"|error (rates?|logs?|counts?|handlers?|handling|reporting)"
    r"|trace ?routes?|panic button|emergency contacts?)\b"
    r"|\w+-\w"
    r"|.*\b(successfully|completed|cleared|resolved|back to normal)\W*$",
    re.I,
)
# Any of these words means that the entry is not harmless after all.
STILL_A_PROBLEM = re.compile(
    r"\b(not|never|stopped|down|offline|unavailable|unreachable|exceeded|lost"
    r"|fail(s|ed|ure|ures|ing)?|crash(ed)?|required|pending)\b",
    re.I,
)

# Used only when an entry has no level of its own.
INFERRED_LEVELS = (
    (
        "critical",
        re.compile(
            r"\b(outage|kernel panic|out of memory|data loss|system down)\b"
            r"|^(critical|alert|emergency|panic)\b.*\b(errors?|fail(ed|ure|ures|s)?"
            r"|faults?|down|lost|exceeded|full|crash(ed)?|shutdown)\b",
            re.I,
        ),
    ),
    (
        "error",
        re.compile(
            # \w* also finds names such as ValueError and NullPointerException.
            r"\b((?<!\bfor )(?<!\bon )\w*errors?(?! (?:logs?|handlers?|handling|reporting)\b)"
            r"|\w*exceptions?|fail(ed|ure|ures|s)?|refused|denied"
            r"|unreachable|unavailable|rejected|aborted|timed out|timeout"
            r"|crash(ed)?|no space left|no response|not responding|could not"
            r"|unable to|severe|connection reset(?! to\b)|segmentation fault|segfault"
            r"|deadlock(?! detect(?:ion|or))|unexpectedly|(certificate|licen[cs]e|password) (has )?expired"
            r")\b"
            # "Interface ge-0/0/1 is down", but not "Service shutting down".
            r"|\b(interface|link|port|tunnel|host|node|server|service|site|gateway"
            r"|router|switch|database|network|connection|peer|neighbou?r"
            r"|\w*ethernet[\d/.:]*)\b"
            r"(.{0,60}\b(is|are|went|state to|state|status)[:=]?( now)?| (?=\S{0,40}\d)\S{1,60})? down\b"
            r"|\bHTTP/\d(\.\d)?\"? 5\d\d\b",
            re.I,
        ),
    ),
    (
        "warning",
        re.compile(
            r"\b(high latency|degraded|retry(ing)?|slow|deprecated"
            r"|packet loss|threshold)\b"
            r"|\b(disk|volume|storage|memory|file ?system|partition|drive|swap|inodes?)"
            r"\b.{0,60}\b(9\d|100) ?(%|percent) (full|used)\b",
            re.I,
        ),
    ),
)

# Wording that says there was no problem. The lookarounds keep real failures such
# as "Bind to 0.0.0.0 failed" and "no response timeout".
_PROBLEM = (
    r"(errors?|failures?|failed|exceptions?|timeouts?|outages?|packet loss"
    r"|deadlocks?|segfaults?)\b"
)
NEGATED = re.compile(
    r"(?<![\w.])(no|without|zero|0) (?!(?:response|reply|answer)\b)"
    rf"((\w+ )?{_PROBLEM}|(\w+ ){{2}}(errors?|exceptions?)\b)"
    rf"( (or|and|nor) (\w+ )?{_PROBLEM})*"
    r"|\berrors?( count| rate)?\s*[:=]\s*(none\b|0\b(?!\.\d*[1-9]))"
    r"|\berror[- ]free\b"
    r"|\b(errors?|alerts?|thresholds?) (is |was |were |has been |have been )?"
    r"(cleared|resolved|fixed)\b"
    r"|\berror rates? (\w+ ){0,3}normal\b",
    re.I,
)
# A fault that is over. It must end the message and leave no doubt, because
# missing a real fault is worse than reporting one too many.
RECOVERED = re.compile(
    r"\b((failures?|timeouts?|outages?|packet loss)"
    r" (is |was |were |has been |have been )?(now )?(cleared|resolved|fixed|ended)"
    r"|(recovered|restored|back online|back up) (after|from|following) (\w+ ){0,3}"
    rf"{_PROBLEM})[.!\s]*$",
    re.I,
)
DOUBT = re.compile(
    r"\?|n't\b|^(has|have|is|was|did)\b|\b(not|never|no|until|till|when|if|once|whether"
    r"|unless|before|still|but|again|down|offline|unavailable|fail(s|ed|ing)?|cannot"
    r"|unable|waiting|awaiting|pending|attempt(s|ed|ing)?|try(ing)?|tried|to be|partially"
    r"|partly|only|half|some|most|of|\d+)\b",
    re.I,
)

SEVERITY_BY_LEVEL = {
    "critical": "Critical",
    "error": "High",
    "warning": "Medium",
}


def _is_ordinary_word(match, text):
    """Tell "Critical update installed" from "CRITICAL Database stopped"."""

    word = match["level"]

    if (
        word.isupper()
        or word.lower() not in ORDINARY_WORDS
        or SET_APART.search(match[0])
        or match.end() == len(text)
    ):
        return False

    if not ORDINARY_PHRASES.match(text):
        return False

    # "Trace route ... failed" is a problem, but "trace" is not its level.
    return word.lower() == "trace" or not STILL_A_PROBLEM.search(text)


def _find_level(text):
    """Return (level, message) from an explicit level, or (None, text)."""

    match = LEADING_LEVEL.match(text)
    if match and not _is_ordinary_word(match, text):
        return LEVEL_NAMES[match["level"].upper()], text[match.end():].strip()

    match = TAGGED_LEVEL.search(text)
    if match:
        name = match["a"] or match["b"] or match["c"]
    else:
        match = CAPITAL_LEVEL.search(text)
        name = match["level"] if match else None

    if name is None:
        return None, text

    message = f"{text[:match.start()]} {text[match.end():]}"
    return LEVEL_NAMES[name.upper()], " ".join(message.split())


def _infer_level(message):
    # Only the harmless wording is ignored, so "Backup failed, no errors logged"
    # is still an error.
    message = NEGATED.sub(" ", message)

    recovery = RECOVERED.search(message)
    if recovery and not DOUBT.search(message[:recovery.start()]):
        message = message[:recovery.start()]

    for level, pattern in INFERRED_LEVELS:
        if pattern.search(message):
            return level

    return "unclassified"


def _prepare_lines(lines):
    """Return (original, masked) pairs without invisible characters.

    Very long lines are shortened.

    Each line is masked before its final cut, so that no part of a password is left
    at the end. The word that the first cut may have split is dropped as well.
    """

    lines = [remove_invisible(line)[0] for line in lines]
    originals = [line[:2 * MAX_LINE_LENGTH] for line in lines]
    pairs = []

    for line, original, masked in zip(lines, originals, mask_lines(originals)):
        if len(line) > len(original):
            if not masked.endswith(HIDDEN):
                masked = masked[:max(masked.rfind(" ") + 1, len(masked) - 500)]
        if len(line) > len(original) or len(masked) > MAX_LINE_LENGTH:
            masked = masked[:MAX_LINE_LENGTH].rstrip()
            # Without text before it, a space would join this to the entry above.
            masked = masked + CUT if masked else CUT.lstrip()

        pairs.append((original[:MAX_LINE_LENGTH], masked))

    return pairs


def parse_line(line, line_number=1):
    """Turn one log line into a structured entry."""

    raw = line.strip()
    timestamp = None
    text = raw

    match = TIMESTAMP.match(raw)
    if match:
        timestamp = match["timestamp"]
        text = raw[match.end():]

    level, message = _find_level(text)
    level_source = "explicit"

    if level is None:
        level = _infer_level(message)
        level_source = "none" if level == "unclassified" else "inferred"

    return {
        "line_number": line_number,
        "timestamp": timestamp,
        "level": level,
        "level_source": level_source,
        "message": message or raw,
        "raw": raw,
    }


def normalise_message(message):
    """Replace values that change between repeats of the same event."""

    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "<ip>", message)
    text = re.sub(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", "<mac>", text, flags=re.I)
    text = re.sub(
        r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "<id>", text, flags=re.I
    )
    text = re.sub(r"\b0x[0-9a-f]+\b", "<hex>", text, flags=re.I)
    # HTTP status codes stay, because 404 and 500 are different failures.
    return re.sub(
        r"((?:\bHTTP(?:/\d(?:\.\d)?)?|(?:\b|_)(?:http[ _-]?)?status(?:[ _-]?code)?"
        r"|\bcode)[\"' =:]{1,4}[1-5]\d\d\b"
        # "Returned 500", but not "returned 500 rows".
        r"|\b(?:returned|responded|response)(?: with)?[ =:]{1,3}[1-5]\d\d"
        r"(?=\s*$|[,;)\]]| (?:from|after|for|to|in|on)\b))|\d+(?:\.\d+)?",
        lambda match: match[1] or "<n>",
        text,
        flags=re.I,
    )


SETTING = re.compile(
    r"[\w.-]+(?: [\w.-]+){0,4}\s*[:=]\s*(?:true|false|yes|no|on|off|none|\d\w*)$",
    re.I,
)


def filter_entries(entries, levels):
    """Return only the entries whose level is in levels."""

    wanted = {level.lower() for level in levels}
    return [entry for entry in entries if entry["level"] in wanted]


def find_patterns(entries):
    """Group warning, error and critical entries that describe the same event."""

    groups = {}

    for entry in filter_entries(entries, ("critical", "error", "warning")):
        key = (entry["level"], normalise_message(entry["message"]).lower())
        groups.setdefault(key, []).append(entry)

    patterns = []

    for (level, _), items in groups.items():
        messages = {item["message"] for item in items}
        example = items[0]["message"]

        patterns.append({
            "level": level,
            "pattern": (
                example if len(messages) == 1 else normalise_message(example)
            ),
            "example": example,
            "count": len(items),
            "first_seen": items[0]["timestamp"],
            "last_seen": items[-1]["timestamp"],
            "line_numbers": [item["line_number"] for item in items],
        })

    patterns.sort(key=lambda item: (LEVELS.index(item["level"]), -item["count"]))
    return patterns


class LogAnalyser:

    def parse_logs(self, log_lines):
        """Parse lines and keep indented stack-trace lines with their entry.

        An indented problem below an INFO entry is an event of its own, unless it
        looks like a setting, such as "timeout: 30". Passwords and similar values
        are hidden first, so they never reach a result or report.
        """

        entries = []
        # The lines of the newest entry. Joining them once keeps long entries fast.
        raw_lines = []

        for number, (original, line) in enumerate(_prepare_lines(log_lines), start=1):
            if not line.strip():
                continue

            entry = parse_line(line, number)

            # Hiding a value can remove the word that shows a problem. Only the
            # level is taken from this second reading, never its text.
            if line != original:
                second = parse_line(mask_for_level(original))
                if LEVELS.index(second["level"]) < LEVELS.index(entry["level"]):
                    entry["level"] = second["level"]
                    entry["level_source"] = second["level_source"]

            is_continuation = (
                entries
                and line[:1].isspace()
                and entry["timestamp"] is None
                and entry["level_source"] != "explicit"
                and (
                    entry["level"] == "unclassified"
                    or entries[-1]["level"] != "info"
                    or SETTING.match(entry["message"])
                )
            )

            if is_continuation:
                raw_lines.append(line.rstrip())
                continue

            if len(raw_lines) > 1:
                entries[-1]["raw"] = "\n".join(raw_lines)

            entries.append(entry)
            raw_lines = [entry["raw"]]

        if len(raw_lines) > 1:
            entries[-1]["raw"] = "\n".join(raw_lines)

        return entries

    def analyse_logs(self, log_lines):
        """Analyse technical logs and identify repeated failures."""

        entries = self.parse_logs(log_lines)
        by_level = {level: filter_entries(entries, [level]) for level in LEVELS}
        patterns = find_patterns(entries)

        severity = "Low"
        severity_reason = "No warnings, errors or critical events were found."

        for level in ("critical", "error", "warning"):
            count = len(by_level[level])

            if count:
                severity = SEVERITY_BY_LEVEL[level]
                noun = "entry" if count == 1 else "entries"
                severity_reason = (
                    f"The most serious level found is {level} ({count} {noun})."
                )
                break
        else:
            if by_level["unclassified"]:
                severity_reason = (
                    "No warnings, errors or critical events were recognised, but "
                    "some entries have no recognisable level. Check them by hand."
                )

        return {
            "report_id": make_report_id("LOG"),
            "created_at": utc_now().isoformat(),
            "severity": severity,
            "severity_reason": severity_reason,
            "total_logs": len(entries),
            "critical_count": len(by_level["critical"]),
            "error_count": len(by_level["error"]),
            "warning_count": len(by_level["warning"]),
            "info_count": len(by_level["info"]),
            "unclassified_count": len(by_level["unclassified"]),
            "critical_logs": [entry["raw"] for entry in by_level["critical"]],
            "error_logs": [entry["raw"] for entry in by_level["error"]],
            "warning_logs": [entry["raw"] for entry in by_level["warning"]],
            "repeated_errors": [
                {"error": item["pattern"], "count": item["count"]}
                for item in patterns
                if item["level"] == "error" and item["count"] > 1
            ],
            "patterns": patterns,
            "suggestions": suggest_fixes(patterns),
            "entries": entries,
            "status": "Analysis completed",
        }


if __name__ == "__main__":

    from pathlib import Path

    sample = Path(__file__).parents[1] / "data" / "tickets" / "sample_logs.txt"
    result = LogAnalyser().analyse_logs(
        sample.read_text(encoding="utf-8").splitlines()
    )

    print("\nLOG ANALYSIS REPORT")
    print("=" * 50)

    for key, value in result.items():
        print(f"{key}: {value}")
