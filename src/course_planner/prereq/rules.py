"""Stored rule contract (C9), types only.

Owner: U2 Prerequisite Engine (Carey). Seeded by U3 Code Generation from
component-methods.md C9 (U3 code generation plan, Question 1:A). No logic here.
"""

from typing import Literal

from pydantic import BaseModel

from course_planner.prereq.evaluator import Rule

RuleKind = Literal["prerequisite", "corequisite"]


class StoredRule(BaseModel):
    """A course's parsed prerequisite or corequisite rule, as stored in the snapshot."""

    course: str
    kind: RuleKind
    original_text: str
    rule: Rule | None
    verified: bool
    method: Literal["pattern", "llm"]
    assumptions: tuple[str, ...] = ()  # FR-5.6 default "and/or" reading notes
