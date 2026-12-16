"""Course codes and clause IDs in prerequisite text (BR-COD, BR-CLA).

Owner: U2 Prerequisite Engine (Carey). One shared scanner, so the Pattern Parser (C10), the
Parse Checks (C11), and the unverified checklist (C14) always find the same codes (BR-COD-3).
"""

import re

COURSE_CODE_PATTERN = r"^[A-Z]{2,5} \d{4}$"
CLAUSE_ID_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
CLAUSE_ID_MAX = 48
MAX_RULE_TEXT = 1000  # BR-PAT-10, SECURITY-05

_COURSE_RE = re.compile(COURSE_CODE_PATTERN)
_CLAUSE_RE = re.compile(CLAUSE_ID_PATTERN)

# Linear-time alternation, no nested repetition (BR-ERR-4).
_SCAN = re.compile(
    r"(?P<code>\b[A-Z]{2,5}) ?(?P<num>\d{4})(?!\d)"
    r"|(?P<bare>\b\d{4})(?!\d)"
    r"|(?P<conn>(?i:\bor\b|\band\b)|[,;/])"
    r"|(?P<other>\S)"
)


def is_course_code(value: str) -> bool:
    """True when `value` is a normalized course code such as "CS 2110"."""
    return _COURSE_RE.fullmatch(value) is not None


def is_clause_id(value: str) -> bool:
    """True when `value` is a valid clause ID such as "permission-of-instructor"."""
    return len(value) <= CLAUSE_ID_MAX and _CLAUSE_RE.fullmatch(value) is not None


def subject_of(code: str) -> str:
    """The subject of a course code ("CS 2110" -> "CS")."""
    return code.split(" ", 1)[0]


def codes_in_text(text: str) -> tuple[str, ...]:
    """Course codes named in free text, in order of first appearance (BR-COD-1 to BR-COD-3).

    A bare 4-digit number takes the previous subject only right after "or", "and", ",", ";",
    or "/" ("MATH 1110 or 1910"); after any other word it is not a course ("Fall 2025").
    """
    found: dict[str, None] = {}
    subject: str | None = None
    after_connector = False
    for match in _SCAN.finditer(text):
        if match["code"]:
            subject = match["code"]
            found.setdefault(f"{subject} {match['num']}", None)
            after_connector = False
        elif match["bare"]:
            if subject is not None and after_connector:
                found.setdefault(f"{subject} {match['bare']}", None)
            after_connector = False
        elif match["conn"]:
            after_connector = True
        else:
            # Single non-space characters; a run of letters keeps resetting the flag.
            after_connector = False
    return tuple(found)


def clause_slug(reason: str) -> str:
    """Base clause ID for a clause text (BR-CLA-3): lowercase words joined with "-".

    Cut to `CLAUSE_ID_MAX` characters at a word boundary; "clause" when no word is left.
    """
    words = re.findall(r"[a-z0-9]+", reason.lower())
    slug = ""
    for word in words:
        candidate = f"{slug}-{word}" if slug else word
        if len(candidate) > CLAUSE_ID_MAX:
            break
        slug = candidate
    if not slug and words:
        slug = words[0][:CLAUSE_ID_MAX]
    return slug or "clause"


def clause_key(reason: str) -> str:
    """Meaning key for a clause text (BR-CLA-2): same key, same clause."""
    words = re.sub(r"[^a-z0-9 ]", " ", reason.lower()).split()
    if words and words[0] == "or":
        words = words[1:]
    return " ".join(word for word in words if word not in {"a", "an", "the", "its"})
