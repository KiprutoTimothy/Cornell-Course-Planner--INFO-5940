import json
import re
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, Field

from course_planner.prereq import StoredRule


class CourseRecord(BaseModel):
    code: str
    title: str
    description: str = ""
    learning_outcomes: tuple[str, ...] = ()
    credits_min: int = Field(ge=0, le=12)
    credits_max: int = Field(ge=0, le=12)
    prerequisite_text: str = ""
    corequisite_text: str = ""
    forbidden_overlaps: tuple[str, ...] = ()
    when_offered: str = ""
    terms_offered: tuple[str, ...] = ()
    distribution_categories: tuple[str, ...] = ()
    roster_url: str = ""
    subject: str = ""


class RawRosterResponse(BaseModel):
    term: str
    subject: str
    classes: list[dict[str, object]] = Field(default_factory=list)


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.rosters = root / "rosters"
        self.rules_path = root / "prereq_rules.json"

    def has_roster(self, term: str, subject: str) -> bool:
        return (self.rosters / term / f"{subject}.json").is_file()

    def save_roster(self, term: str, subject: str, raw: RawRosterResponse) -> None:
        target = self.rosters / term / f"{subject}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(raw.model_dump_json(indent=2), encoding="utf-8")

    def iter_courses(self) -> Iterator[CourseRecord]:
        """One record per course code across every saved term.

        A course listed in several terms keeps the record from the newest term, with the
        offering terms of all of them (the index stores each code once).
        """
        merged: dict[str, CourseRecord] = {}
        paths = sorted(self.rosters.glob("*/*.json"), key=lambda p: _term_key(p.parent.name))
        for path in paths:
            payload = json.loads(path.read_text(encoding="utf-8"))
            response = RawRosterResponse.model_validate(payload)
            for item in response.classes:
                record = self._course_record(response.term, item)
                if not record.code:
                    continue
                previous = merged.get(record.code)
                if previous is not None:
                    terms = sorted({*previous.terms_offered, *record.terms_offered}, key=_term_key)
                    record = record.model_copy(update={"terms_offered": tuple(terms)})
                merged[record.code] = record
        yield from merged.values()

    def _course_record(self, term: str, item: dict[str, object]) -> CourseRecord:
        if "catalogNbr" in item:
            return roster_class_record(term, item)
        code = str(item.get("code", "")).strip().upper()
        data = item
        learning_outcomes = data.get("learning_outcomes", ())
        forbidden_overlaps = data.get("forbidden_overlaps", ())
        terms_offered = data.get("terms_offered", ())
        distribution_categories = data.get("distribution_categories", ())
        return CourseRecord(
            code=code,
            title=str(data.get("title", "")),
            description=str(data.get("description", "")),
            learning_outcomes=tuple(str(x) for x in learning_outcomes)
            if isinstance(learning_outcomes, (list, tuple))
            else (),
            credits_min=int(str(data.get("credits_min", data.get("credits", 3)))),
            credits_max=int(str(data.get("credits_max", data.get("credits", 3)))),
            prerequisite_text=str(data.get("prerequisite_text", "")),
            corequisite_text=str(data.get("corequisite_text", "")),
            forbidden_overlaps=tuple(str(x) for x in forbidden_overlaps)
            if isinstance(forbidden_overlaps, (list, tuple))
            else (),
            when_offered=str(data.get("when_offered", "")),
            terms_offered=tuple(str(x) for x in terms_offered)
            if isinstance(terms_offered, (list, tuple))
            else (term,),
            distribution_categories=tuple(str(x) for x in distribution_categories)
            if isinstance(distribution_categories, (list, tuple))
            else (),
            roster_url=str(data.get("roster_url", "")),
            subject=code.split(" ", 1)[0] if " " in code else str(data.get("subject", "")),
        )

    def load_rules(self) -> list[StoredRule]:
        if not self.rules_path.is_file():
            return []
        payload = json.loads(self.rules_path.read_text(encoding="utf-8"))
        return [StoredRule.model_validate(item) for item in payload]

    def save_rules(self, rules: list[StoredRule]) -> None:
        self.rules_path.parent.mkdir(parents=True, exist_ok=True)
        self.rules_path.write_text(
            json.dumps([rule.model_dump(mode="json") for rule in rules], indent=2),
            encoding="utf-8",
        )


# Class Roster API records ----------------------------------------------------------------------

_SEASON = {"SP": 0, "SU": 1, "FA": 2, "WI": -1}
_LAST_TERM = re.compile(r"(\d{4})(SP|SU|FA|WI)")
_CODE_IN_TEXT = re.compile(r"\b([A-Z]{2,5}) ?(\d{4})\b")
ROSTER_BROWSE = "https://classes.cornell.edu/browse/roster/{term}/class/{subject}/{number}"


def _term_key(term: str) -> tuple[int, int]:
    match = re.fullmatch(r"(SP|SU|FA|WI)(\d{2})", term)
    return (int(match.group(2)), _SEASON[match.group(1)]) if match else (0, 0)


def _text(value: object) -> str:
    return " ".join(str(value).split()) if value not in (None, "") else ""


def roster_class_record(term: str, item: dict[str, object]) -> CourseRecord:
    """Map one class from the Class Roster API (`search/classes.json`) to a course record."""
    subject = _text(item.get("subject")).upper()
    number = _text(item.get("catalogNbr"))
    groups = [g for g in item.get("enrollGroups") or [] if isinstance(g, dict)]  # type: ignore[attr-defined]
    low = [g["unitsMinimum"] for g in groups if isinstance(g.get("unitsMinimum"), int | float)]
    high = [g["unitsMaximum"] for g in groups if isinstance(g.get("unitsMaximum"), int | float)]
    credits_min = max(0, min(12, int(min(low)))) if low else 3
    credits_max = max(credits_min, min(12, int(max(high)))) if high else credits_min
    terms = {
        f"{season}{year[2:]}"
        for year, season in _LAST_TERM.findall(_text(item.get("lastTermsOffered")))
    }
    terms.add(term)
    outcomes = item.get("catalogOutcomes")
    attrs = item.get("crseAttrs")
    overlaps = _text(item.get("catalogForbiddenOverlaps"))
    return CourseRecord(
        code=f"{subject} {number}",
        title=_text(item.get("titleLong")) or _text(item.get("titleShort")),
        description=_text(item.get("description")),
        learning_outcomes=tuple(_text(o) for o in outcomes if _text(o))
        if isinstance(outcomes, list)
        else (),
        credits_min=credits_min,
        credits_max=credits_max,
        prerequisite_text=_text(item.get("catalogPrereq")) or _text(item.get("catalogPrereqCoreq")),
        corequisite_text=_text(item.get("catalogCoreq")),
        forbidden_overlaps=tuple(
            dict.fromkeys(f"{s} {n}" for s, n in _CODE_IN_TEXT.findall(overlaps))
        ),
        when_offered=_text(item.get("catalogWhenOffered")),
        terms_offered=tuple(sorted(t for t in terms if t[:2] in ("SP", "FA")) or [term]),
        distribution_categories=tuple(
            _text(a.get("descrformal"))
            for a in attrs
            if isinstance(a, dict) and a.get("descrformal")
        )
        if isinstance(attrs, list)
        else (),
        roster_url=ROSTER_BROWSE.format(term=term, subject=subject, number=number),
        subject=subject,
    )
