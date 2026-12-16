import json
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
        for path in sorted(self.rosters.glob("*/*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            response = RawRosterResponse.model_validate(payload)
            for item in response.classes:
                yield self._course_record(response.term, item)

    def _course_record(self, term: str, item: dict[str, object]) -> CourseRecord:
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
