"""Hides passwords, tokens, keys and email addresses in log and ticket text.

It also removes invisible characters, which can carry instructions that a person
doesn't see but an AI tool may read and follow.

This recognises common formats only, so people still have to check what they share.

An uploaded file can contain any text, so a crafted line must not freeze the app.
Each repeat below has an upper limit, starts only once in a run, or always ends in
a match, which means that no text is read many times. A test times such lines.
"""

import re

# Colour codes are common in logs and carry no text, so they are not reported.
_COLOUR = re.compile(r"\x1b\[[0-9;:]*m")
# Emoji, and letters of languages that use joiners. None of these is removed below,
# so a removed character can't protect the one after it.
_JOINS = (
    r"\u00a9\u00ae\u0600-\u061b\u061d-\u109f\u1780-\u17b3\u203c-\u2049\u2100-\u27bf"
    r"\u2900-\u2bff\u3030-\u303d\u3297-\u3299\U0001f000-\U0001faff"
)
_FIRST_WORD = (
    r"(?i:crit|fatal|emerg|panic|alert|err|severe|warn|notice|info|debug|trace|kernel)"
)
_INVISIBLE = re.compile(
    # One joiner or variation selector after such a character is normal text. More
    # in a row is not, apart from the pair inside emoji such as a rainbow flag.
    rf"(?<=[{_JOINS}])(?:\ufe0f\u200d(?=[{_JOINS}])"
    r"|[\u200c\u200d\ufe0e\ufe0f](?![\u061c\u200b-\u200f\ufe00-\ufe0f\U000e0000-\U000e0fff]))"
    r"|(?<=[0-9#*])\ufe0f(?=\u20e3)"
    # Terminal commands, such as a hidden link or a moved cursor. An unfinished one
    # must not remove the text or the lines after it.
    r"|(?P<hidden>\x1b\][^\x00-\x1f\x7f-\x9f\u2028\u2029]*(?:\x07|\x1b\\)"
    # A letter ends the command. In an unfinished one it can be the start of a word,
    # such as ERROR, and is kept unless it is clearly part of the command.
    rf"|\x1b\[[0-?]*(?:(?!{_FIRST_WORD})"
    rf"(?:[mKJHhl]|(?<=[0-9])G|[@-~](?![A-Za-z])|[@-~](?={_FIRST_WORD})))?"
    # Control characters other than tab and line breaks
    r"|[\x00-\x08\x0e-\x1f\x7f-\x9f]"
    # Zero-width and direction characters, fillers, selectors and Unicode tags
    r"|[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
    r"\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb\U00013430-\U0001345f"
    r"\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff])"
)

HIDDEN = "[hidden]"
HIDDEN_EMAIL = "[hidden email]"
HIDDEN_KEY = "[hidden private key]"

_NAME = (
    # "PWD=/home/jo" is a folder
    r"(?:pass(?:word|code|phrase|wd)s?|pwd(?!=/)|secrets?|token|credentials?"
    r"|(?:api|access|account|private|secret|shared|auth)[ _-]?key"
    r"|(?:session|csrf|xsrf)[ _-]?id|(?<![a-z0-9])(?:pin|otp|sid|psk)"
    # "pass: 12" can be a test result
    r"|_pass|(?<![a-z0-9])pass(?==))"
    r"(?:_value|_hash|_base)?"
)

_LEVEL = r"(?:critical|crit|fatal|emerg|panic|alert|error|err|severe|warn(?:ing)?|info|debug)\b"
_SETTING = r"[\"']?[\w.-]{1,40}\\?[\"']?\s?[:=]"

# In "token: expired" the word describes the problem. It is kept when it stands
# alone, so "password=reset-Me-2026" is still hidden.
_STATUS = (
    r"(?!(?:true|false|null|none|nil|yes|no|not|is|are|was|has|have|had|been|and|or|for|from"
    r"|the|a|an|to|in|on|by|of|with|at|will|must|should|could|cannot|can|too|this|your|user"
    r"|do|does|did|if|it|i|we|they|he|she|when|after|because|still|please|as|than"
    r"|expir(?:ed|y|es|ing)|(?:in)?valid(?:ated|ation)?|missing|required|fail(?:ed|ure|s|ing)?"
    r"|(?:in)?correct|wrong|rejected|denied|refused|unknown|empty|mismatch(?:ed)?|errors?"
    r"|reset|refresh(?:ed|ing)?|authenticat(?:ed|ion)|verif(?:ied|ication)|cop(?:y|ied)"
    r"|unreachable|unavailable|time(?:d|out)|(?:un)?locked|changed?|rotat(?:ed|ion)"
    r"|deliver(?:ed|y)|accepted|sent|received|created|updated?|deleted|removed|generated"
    r"|renew(?:ed|al)|revoked|resolved|disabled|enabled|blocked|success(?:ful|fully)?|ok"
    r"|lookup|service|server|request(?:ed)?|endpoint|store|check(?:ed)?|login|sign-in"
    r"|n/a|unset|set|used|unused|found|lost|forgotten|stolen|weak|strong|old|new"
    r"|permission|access|unable|connection|line|load(?:ed|ing)?|read(?:ing)?|writ(?:e|ing)"
    r"|[45]\d\d(?= [a-z]))"
    r"[.,;:!?)\]}\"']{0,3}(?=\s|$|(?<=[,;])[\w.-]{1,40}[:=]))"
)

# Up to a space. A separator ends it only if another setting or a level follows.
_VALUE = rf"(?:[^\s,;&|]|[,;&|](?!{_SETTING}|{_LEVEL}|$))+"

_KEY_START = re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----")
_KEY_END = re.compile(r"-----END [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----")

_RULES = (
    (re.compile(rf"{_KEY_START.pattern}.*?(?:{_KEY_END.pattern}|\Z)", re.S), HIDDEN_KEY),
    # user:password@ in an address, but not host:443/path@2 or "host:443","x":"a@b"
    (
        re.compile(
            r"(://[^\s/:@\"'<>]{0,64}:)(?!\d{1,5}(?:[^\w@:.%!$*+~-]|$))"
            r"(?:[^\s/\"'<>]{1,256}(?=@)|[^\s@\"'<>]{1,256}(?=@))"
        ),
        rf"\1{HIDDEN}",
    ),
    # curl -u user:password
    (re.compile(r"((?<!\S)(?:-u|--user)[ =][^\s:]{1,64}:)\S+"), rf"\1{HIDDEN}"),
    # Authorization: Basic ..., Cookie: name=value; name=value
    (
        re.compile(
            r"((?<![a-z0-9])(?:proxy-)?authorization\\?[\"']?\s?[:=]\s?\\?[\"']?"
            r"[a-z]{1,20} )(?=[^\s]{6})" + _STATUS + r"[^\s\"',;]+",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    (
        re.compile(
            r"((?<![a-z0-9])(?:set-)?cookie\\?[\"']?\s?[:=]\s?\\?[\"']?)"
            r"[\w.-]{1,100}=[^\s;\"']*(?:;\s?[\w.-]{1,100}=[^\s;\"']*)*",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    (
        re.compile(r"((?<![a-z0-9])bearer )(?=[^\s\d]{0,200}\d)(?![\w.-]{1,40}=\w)[\w.~+/=-]{8,}", re.I),
        rf"\1{HIDDEN}",
    ),
    # <password>...</password>
    (
        re.compile(rf"(<[\w:.-]{{0,40}}?{_NAME}(?: [^<>]{{0,100}})?>)[^<]+", re.I),
        rf"\1{HIDDEN}",
    ),
    # A passphrase is several words, up to the next setting or level
    (
        re.compile(
            r"(passphrase\\?[\"']?\s{0,5}[:=]\s{0,5})"
            r"(?!\s|(?:accepted|changed|denied|expired|failed|incorrect|invalid|missing"
            r"|refused|rejected|required|wrong|does|is|was|not)\b)"
            rf"[^\s,;]+(?: (?!{_SETTING}|{_LEVEL})[^\s,;]+){{0,11}}",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # password=..., "api_key": "...", db_password => ..., password is: ...
    (
        re.compile(
            rf"({_NAME}\\{{0,3}}[\"']?(?: (?:is|was))?\s{{0,10}}"
            r"(?:=>|:=|==?(?![=>])|:(?!=)|%3D)\s{0,10})"
            r"(?:\\\"[^\"]+\\\"|\"(?:\\.|[^\"\\])+\"|'[^']+'"
            rf"|(?!\[hidden){_STATUS}{_VALUE})",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # --password value
    (
        re.compile(
            r"((?<!\S)--?(?:password|passwd|pass|pwd|token|secret|api-key)\s{1,5})"
            r"(?![-\[])\S+",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # "My password is Summer2026" and "password Summer2026". A digit is needed,
    # so "password is not working" is kept.
    (
        re.compile(
            r"((?<![a-z0-9])(?:pass(?:word|code|phrase|wd)|pwd|pin|otp|token|secret|api key)"
            r"(?:'s|\u2019s)?(?:\s(?:is|was|to|as|-|\u2013))?\s{1,3})"
            r"(?=[^\s\d]{0,64}\d)(?!https?://|\d{4}-\d\d-\d\d|\d{1,2}:\d\d)\S{4,}",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # "The password was changed to Summer2026", "password for Jo is Summer2026"
    (
        re.compile(
            r"((?<![a-z0-9])pass(?:word|code)(?: [a-z'\u2019]{1,20}){1,4}? (?:is|to|was) )"
            r"(?=[^\s\d]{0,64}\d)(?=[^\sa-z]{0,64}[a-z])(?!https?://|\d{1,2}(?:st|nd|rd|th)\b)"
            r"\S{6,}",
            re.I,
        ),
        rf"\1{HIDDEN}",
    ),
    # Signed links
    (re.compile(r"([?&](?:sig|signature|key|auth)=)[^&\s\"'#]+", re.I), rf"\1{HIDDEN}"),
    # Well-known key formats, wherever they appear
    (
        re.compile(
            r"(?<![A-Za-z0-9])(?:A[KS]IA[0-9A-Z]{16}|gh[pousr]_\w{20,}"
            r"|github_pat_\w{20,}|hf_\w{20,}|AIza[\w-]{30,})"
            r"|(?<![\w-])(?:sk-[\w-]{20,}|xox[a-z]-[\w-]{10,}"
            r"|eyJ[\w-]{10,}\.[\w-]{10,}(?:\.[\w-]*)?)"
        ),
        HIDDEN,
    ),
    # Not systemd units such as getty@tty1.service
    (
        re.compile(
            r"(?<![\w.+-])[\w.+-]{1,64}@(?![\w.-]{1,100}\.(?:service|socket|timer|mount|slice"
            r"|scope|target|device)(?![\w-]|\.\w))(?:[\w-]{1,63}\.){1,8}[a-z]{2,24}(?![\w-])",
            re.I,
        ),
        HIDDEN_EMAIL,
    ),
)

# A private key has about 50 lines at most, for the longest common key.
_MAX_KEY_LINES = 100
_KEY_HEADER = re.compile(r"(?:Proc-Type|DEK-Info): ")
_KEY_TEXT = re.compile(r"[A-Za-z0-9+/]+={0,2}")

# A hidden value that is only words, such as "request timed out"
_WORDS = re.compile(r"[\"']?[a-z]+(?:[ ,][a-z]+)*[\"']?[.,;]?", re.I)


def remove_invisible(text):
    """Return the text without invisible characters, and how many were removed."""

    removed = 0

    def replace(match):
        nonlocal removed
        if match["hidden"] is None:
            return match[0]
        removed += len(match[0])
        return ""

    text = _INVISIBLE.sub(replace, _COLOUR.sub("", text))
    return text, removed


def mask_sensitive(text):
    """Return the text with common kinds of secret replaced by [hidden].

    Invisible characters are removed first, so that they can't split a password.
    """

    text, _ = remove_invisible(text)

    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


def mask_for_level(text):
    """Mask a log line, but keep hidden values that are only words.

    Used to find the level of a line, never to show it. "outage@example.com" says
    nothing about a fault, but token="request timed out" does.
    """

    def replace(match):
        if match.re.groups and _WORDS.fullmatch(match[0][len(match[1]):]):
            return match[0]
        return HIDDEN

    for pattern, _ in _RULES:
        text = pattern.sub(replace, text)
    return text


def _mask_key_line(line, has_end):
    """Mask one line inside a private key, or return None for any other line."""

    text = line.strip()

    if not text:
        return ""

    header = _KEY_HEADER.search(text)
    if header:
        return text[:header.start()]

    # Some logs repeat the time before every line of the key.
    before, _, last = text.rpartition(" ")

    if not _KEY_TEXT.fullmatch(last):
        return None

    has_symbol = re.search(r"[0-9+/=]", last)

    if before:
        is_key = len(last) >= 40 or (has_end and len(last) >= 8 and has_symbol)
        return f"{before} {HIDDEN_KEY}" if is_key else None

    # Without the last line of the key, "ValueError" may be an event of its own.
    return "" if has_end or len(last) >= 40 or has_symbol else None


def mask_lines(lines):
    """Mask log lines, including private keys that cover several lines.

    Returns one item for each line, so that line numbers stay correct.
    """

    masked = []
    in_key = False
    end = None

    for index, line in enumerate(lines):
        if in_key:
            if index == end:
                in_key = False
                line = line[_KEY_END.search(line).end():]
                masked.append(mask_sensitive(line) if line.strip() else "")
                continue

            hidden = _mask_key_line(line, end is not None)

            if hidden is not None:
                masked.append(hidden)
                continue

            # An event between the lines of a key. Without an end, the key is over.
            in_key = end is not None

        masked.append(mask_sensitive(line))
        starts = [match.end() for match in _KEY_START.finditer(line)]

        if not in_key and starts and not _KEY_END.search(line, starts[-1]):
            in_key = True
            following = range(index + 1, min(index + 1 + _MAX_KEY_LINES, len(lines)))
            end = next((item for item in following if _KEY_END.search(lines[item])), None)

    return masked


def mask_draft(report):
    """Return a copy of a report whose edited draft is masked for sharing."""

    draft = report.get("suggested_response")

    if not draft:
        return report

    return {
        **report,
        "suggested_response": {
            key: mask_sensitive(value) if isinstance(value, str) else value
            for key, value in draft.items()
        },
    }
