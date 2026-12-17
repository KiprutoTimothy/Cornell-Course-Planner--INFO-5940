"""U4 test support: a scripted fake chat model and fakes for the U1 and U2 ports (Step 14).

Built on U3's fixture catalog (imported, not changed). Only the LLM is faked with scripted
output; U3's validator, fixer, editor, and the U2 evaluator are real (mocking policy).
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from course_planner.agent.config import AgentConfig
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.graph import GraphDeps
from course_planner.agent.models import ReviewedMapping, ReviewedMappings, Skill
from course_planner.planner import StudentProfile
from course_planner.prereq import StoredRule
from tests.support.fixture_catalog import FixtureCatalog, FixtureCourse, reference_chain


class ScriptedChatModel(BaseChatModel):
    """Returns queued replies in order: callables get the messages; exceptions are raised."""

    replies: list[Any] = Field(default_factory=list)
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    call_kwargs: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        self.call_kwargs.append(kwargs)
        if not self.replies:
            raise AssertionError("ScriptedChatModel ran out of replies")
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(messages)
        if isinstance(reply, BaseException):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":  # type: ignore[override]
        return self


def json_reply(obj: Any) -> AIMessage:
    return AIMessage(content=json.dumps(obj))


_call_ids = iter(range(1, 1_000_000))


def tool_reply(name: str, args: dict[str, Any], content: str = "") -> AIMessage:
    return AIMessage(
        content=content, tool_calls=[{"name": name, "args": args, "id": f"call_{next(_call_ids)}"}]
    )


def text_reply(text: str) -> AIMessage:
    return AIMessage(content=text)


def fast_config(**overrides: Any) -> AgentConfig:
    return AgentConfig(llm_backoff_seconds=0, llm_timeout_seconds=5, **overrides)


def make_gateway(model: ScriptedChatModel, **overrides: Any) -> LLMGateway:
    return LLMGateway(fast_config(**overrides), model_factory=lambda thinking: model)


# Ports ------------------------------------------------------------------------------------


def _level(code: str) -> int:
    return int(code.split()[1])


@dataclass
class FakeSearch:
    """Keyword search over fixture titles and descriptions, filtered by level."""

    catalog: FixtureCatalog
    queries: list[str] = field(default_factory=list)

    def query(self, text: str, top_k: int, min_level: int, max_level: int) -> list[FixtureCourse]:
        self.queries.append(text)
        words = {w for w in text.lower().split() if len(w) > 2}
        scored = []
        for course in self.catalog.courses.values():
            hay = f"{course.title} {course.description}".lower()
            score = sum(w in hay for w in words)
            if score and min_level <= _level(course.code) <= max_level:
                scored.append((-score, course.code, course))
        return [c for _, _, c in sorted(scored)[:top_k]]


@dataclass(frozen=True)
class FakeGroundingResult:
    kept: tuple[str, ...]
    dropped: tuple[str, ...]


@dataclass
class FakeGrounding:
    catalog: FixtureCatalog
    fabrications: list[tuple[str, str]] = field(default_factory=list)

    def filter_codes(self, codes: Iterable[str], source: str) -> FakeGroundingResult:
        codes = list(codes)
        kept = tuple(c for c in codes if self.catalog.has_course(c))
        dropped = tuple(c for c in codes if not self.catalog.has_course(c))
        self.fabrications += [(source, c) for c in dropped]
        return FakeGroundingResult(kept, dropped)


@dataclass(frozen=True)
class FakeChecklistItem:
    item_id: str
    kind: str
    label: str
    satisfied: bool
    outside_catalog: bool = False


@dataclass(frozen=True)
class FakeChecklist:
    items: tuple[FakeChecklistItem, ...]


def fake_build_checklist(
    stored: StoredRule,
    taken: frozenset[str],
    confirmed_clauses: frozenset[str],
    loaded_subjects: frozenset[str],
) -> FakeChecklist:
    from course_planner.planner.validator import rule_codes

    items = [
        FakeChecklistItem(code, "course", code, code in taken)
        for code in sorted(rule_codes(stored.rule))
    ]
    return FakeChecklist(tuple(items))


def make_deps(
    catalog: FixtureCatalog, model: ScriptedChatModel, **overrides: Any
) -> tuple[GraphDeps, FakeSearch, FakeGrounding]:
    search, grounding = FakeSearch(catalog), FakeGrounding(catalog)
    gateway = make_gateway(model, **overrides)
    deps = GraphDeps(
        gateway=gateway,
        catalog=catalog,
        search=search,
        grounding=grounding,
        chain_builder=reference_chain(catalog),
        config=gateway.config,
    )
    return deps, search, grounding


# Data -------------------------------------------------------------------------------------


def skills(*names: str) -> list[dict[str, str]]:
    return [{"name": n, "reason": f"needed for {n}"} for n in names]


SIX_SKILLS = (
    "python programming",
    "statistics",
    "machine learning",
    "linear algebra",
    "data science",
    "java data structures",
)


def reviewed(career: str, *names: str, reviewed_by: str = "Revanth") -> ReviewedMappings:
    return ReviewedMappings(
        careers=(
            ReviewedMapping(
                career=career,
                aliases=(),
                skills=tuple(Skill(name=n, reason="r") for n in (names or SIX_SKILLS)),
                reviewed_by=reviewed_by,
            ),
        )
    )


def profile(**overrides: Any) -> StudentProfile:
    data: dict[str, Any] = {
        "student_type": "undergraduate",
        "program": "Information Science",
        "college": "CIS",
        "year": "junior",
        "graduation_term": "FA28",
        "credit_min": 4,
        "credit_max": 12,
        "completed": ["CS 1110"],
    }
    return StudentProfile.model_validate(data | overrides)


def assignments(pairs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    return {"assignments": [{"code": c, "term": t} for c, t in pairs]}
