import re

COURSE_CODE_RE = re.compile(r"^[A-Z]{2,5} \d{4}$")
COURSE_CODE_SEARCH_RE = re.compile(r"\b([A-Za-z]{2,5})\s*[- ]?\s*(\d{4})\b")


class InvalidCourseCodeError(ValueError):
    public_message = "Course codes must use the format 'CS 1110'."


def normalize_course_code(raw: str) -> str:
    compact = re.sub(r"\s+", " ", raw.strip()).upper()
    compact = re.sub(r"^([A-Z]{2,5})[- ](\d{4})$", r"\1 \2", compact)
    compact = re.sub(r"^([A-Z]{2,5})(\d{4})$", r"\1 \2", compact)
    if not COURSE_CODE_RE.fullmatch(compact):
        raise InvalidCourseCodeError(compact)
    return compact


def normalize_course_codes(raw_list: str, max_codes: int = 80) -> list[str]:
    if len(raw_list) > 1_200:
        raise InvalidCourseCodeError(raw_list)
    parts = [part for part in re.split(r"[,;\n]+", raw_list) if part.strip()]
    if len(parts) > max_codes:
        raise InvalidCourseCodeError(raw_list)
    return list(dict.fromkeys(normalize_course_code(part) for part in parts))


def extract_codes(text: str) -> list[str]:
    found: list[str] = []
    for match in COURSE_CODE_SEARCH_RE.finditer(text):
        code = normalize_course_code(f"{match.group(1)} {match.group(2)}")
        if code not in found:
            found.append(code)
    return found


def course_level(code: str) -> int:
    normalized = normalize_course_code(code)
    number = int(normalized.rsplit(" ", 1)[1])
    if number < 1_000 or number > 9_999:
        raise InvalidCourseCodeError(normalized)
    return (number // 1_000) * 1_000
