"""In-memory fixture catalog for U3 tests (U3 code generation plan, Step 12).

Implements `planner.ports.CatalogReader`. Replaced by U1's fixture catalog once U1 exists.
Course data is test-only and simplified; it is not real Cornell catalog data.
"""

from dataclasses import dataclass, field

from course_planner.planner.ports import ChainBuilder
from course_planner.prereq import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    RuleKind,
    Status,
    StoredRule,
    evaluate,
)

LATEST_TERM = "FA26"
BOTH = ["SP25", "FA25", "SP26", "FA26"]
FALL = ["FA24", "FA25", "FA26"]
SPRING = ["SP25", "SP26"]


@dataclass(frozen=True)
class FixtureCourse:
    code: str
    title: str
    credits_min: int
    credits_max: int
    description: str = ""

    @property
    def roster_url(self) -> str:
        subject, number = self.code.split()
        return f"https://classes.cornell.edu/browse/roster/FA26/class/{subject}/{number}"


def req(code: str) -> CourseReq:
    return CourseReq(code=code)


@dataclass
class FixtureCatalog:
    courses: dict[str, FixtureCourse] = field(default_factory=dict)
    history: dict[str, list[str]] = field(default_factory=dict)
    prereqs: dict[str, tuple[Rule | None, str, bool]] = field(default_factory=dict)
    coreqs: dict[str, tuple[Rule | None, str, bool]] = field(default_factory=dict)
    overlap: dict[str, frozenset[str]] = field(default_factory=dict)
    similarity_fails: bool = False
    latest: str = LATEST_TERM

    def add(
        self,
        code: str,
        title: str,
        credits: int | tuple[int, int] = 4,
        history: list[str] | None = None,
        prereq: Rule | None = None,
        coreq: Rule | None = None,
        description: str = "",
        verified: bool = True,
    ) -> "FixtureCatalog":
        low, high = (credits, credits) if isinstance(credits, int) else credits
        self.courses[code] = FixtureCourse(code, title, low, high, description or title)
        self.history[code] = list(BOTH if history is None else history)
        if prereq is not None or not verified:
            self.prereqs[code] = (prereq, f"Prerequisite text for {code}.", verified)
        if coreq is not None:
            self.coreqs[code] = (coreq, f"Corequisite text for {code}.", True)
        return self

    def overlapping(self, a: str, b: str) -> "FixtureCatalog":
        self.overlap[a] = self.overlap.get(a, frozenset()) | {b}
        return self

    # CatalogReader -----------------------------------------------------------------------
    def has_course(self, code: str) -> bool:
        return code in self.courses

    def get_course(self, code: str) -> FixtureCourse | None:
        return self.courses.get(code)

    def offering_terms(self, code: str) -> list[str]:
        return list(self.history.get(code, []))

    def get_rule(self, code: str, kind: RuleKind) -> StoredRule | None:
        table = self.prereqs if kind == "prerequisite" else self.coreqs
        if code not in table:
            return None
        rule, text, verified = table[code]
        method = "pattern" if verified else "llm"
        return StoredRule(
            course=code, kind=kind, original_text=text, rule=rule, verified=verified, method=method
        )

    def forbidden_overlaps(self, code: str) -> frozenset[str]:
        return self.overlap.get(code, frozenset())

    def similarity(self, text: str, code: str) -> float:
        if self.similarity_fails:
            raise RuntimeError("similarity backend unavailable")
        words = set(self.courses[code].description.lower().split())
        return 0.9 if text.lower() in words else 0.1

    def latest_term(self) -> str:
        return self.latest


def standard_catalog() -> FixtureCatalog:
    """18 courses covering every case the U3 stories name."""
    cat = FixtureCatalog()
    cat.add("CS 1110", "Introduction to Computing using Python", description="python programming")
    cat.add("CS 1112", "Introduction to Computing using MATLAB", description="matlab programming")
    cat.overlapping("CS 1112", "CS 1110")
    cat.add(
        "CS 2110",
        "Object-Oriented Programming and Data Structures",
        prereq=AnyOf(items=[req("CS 1110"), req("CS 1112")]),
        description="java data structures programming",
    )
    cat.add(
        "CS 2112",
        "Object-Oriented Design and Data Structures Honors",
        history=FALL,
        prereq=req("CS 1110"),
        description="java data structures honors",
    )
    cat.overlapping("CS 2112", "CS 2110")
    cat.add(
        "CS 2800",
        "Discrete Structures",
        prereq=req("CS 1110"),
        description="logic proofs discrete math",
    )
    cat.add(
        "CS 3110",
        "Data Structures and Functional Programming",
        prereq=AllOf(items=[req("CS 2110"), req("CS 2800")]),
        description="functional programming ocaml",
    )
    cat.add("MATH 1920", "Multivariable Calculus for Engineers", description="calculus")
    cat.add(
        "MATH 2940",
        "Linear Algebra for Engineers",
        prereq=req("MATH 1920"),
        description="linear algebra matrices",
    )
    cat.add(
        "CS 4780",
        "Introduction to Machine Learning",
        prereq=AllOf(
            items=[
                req("CS 2110"),
                req("MATH 2940"),
                ReviewFlag(reason="or equivalent", clause_id="cs4780-equiv"),
            ]
        ),
        description="machine learning statistics",
    )
    cat.add("STSCI 2150", "Introductory Statistics for Biology", description="statistics")
    cat.add(
        "INFO 2950",
        "Introduction to Data Science",
        prereq=AnyOf(items=[req("CS 1110"), req("CS 1112")]),
        coreq=req("STSCI 2150"),
        description="data science statistics python",
    )
    cat.add(
        "ORIE 3500",
        "Engineering Probability and Statistics",
        history=FALL,
        description="probability statistics",
    )
    cat.add(
        "ECE 2300",
        "Digital Logic and Computer Organization",
        history=SPRING,
        description="hardware digital logic circuits",
    )
    cat.add(
        "INFO 4940",
        "Special Topics in Information Science",
        credits=(1, 4),
        history=["SP21", "SP22"],
        description="special topics",
    )
    cat.add("BTRY 3010", "Biological Statistics", history=[], description="biology statistics")
    cat.add("INFO 1998", "Data Science Seminar", credits=1, description="seminar")
    cat.add(
        "INFO 4100",
        "Learning Analytics",
        prereq=ReviewFlag(reason="permission of instructor", clause_id="info4100-poi"),
        description="learning analytics education",
    )
    cat.add(
        "INFO 3300", "Data-Driven Web Applications", verified=False, description="web visualization"
    )
    return cat


def reference_chain(catalog: FixtureCatalog) -> ChainBuilder:
    """A simple `ChainBuilder` for tests, built on the real evaluator (no mocks)."""

    def chain(target: str, taken: frozenset[str]) -> frozenset[str]:
        missing: set[str] = set()
        frontier = [target]
        depth = 0
        while frontier and depth < 6:
            depth += 1
            nxt: list[str] = []
            for code in frontier:
                stored = catalog.get_rule(code, "prerequisite")
                if stored is None:
                    continue
                verdict = evaluate(stored.rule, taken, stored.original_text, stored.verified)
                if verdict.status is Status.NOT_MET:
                    for m in sorted(verdict.missing - missing):
                        missing.add(m)
                        nxt.append(m)
            frontier = nxt
        return frozenset(missing)

    return chain
