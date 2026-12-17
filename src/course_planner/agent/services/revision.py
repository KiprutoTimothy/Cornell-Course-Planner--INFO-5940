"""RevisionService (C27): chat revision through the agent node (Flow 2, BR-REV).

The agent only reads and proposes. This service applies at most one proposal per message with
U3's Plan Editor, validates, fixes, and grounds the answer text.
"""

import re
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from course_planner.agent.errors import ModelOutputError, ServiceInputError, StateError
from course_planner.agent.graph import RECURSION_LIMIT, GraphDeps, build_revision_graph
from course_planner.agent.models import RevisionProposal, Skill
from course_planner.agent.prompt_library import load_prompt
from course_planner.agent.services.models import PlanView, RevisionView, SessionState
from course_planner.agent.services.planning import PlanningService, conflict_view
from course_planner.agent.services.profile import require_profile
from course_planner.agent.skills import level_range
from course_planner.agent.tools import PROPOSAL_TOOLS, ToolContext, make_tools
from course_planner.planner import (
    Plan,
    PlannerInputError,
    StudentProfile,
    annotate_plan,
    apply_plan_change,
    apply_profile_change,
    fix_plan,
    validate_plan,
)

MAX_MESSAGE = 2000  # BR-REV-1
START_OVER = (
    "start over",
    "start from scratch",
    "replan from scratch",
    "full re-plan",
    "full replan",
    "redo the whole plan",
)
ONE_AT_A_TIME = "Please ask for one change at a time, so each change can be checked."
FIELD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "credit_min": ("credit",),
    "credit_max": ("credit",),
    "graduation_term": ("graduat",),
    "unavailable_terms": ("semester", "term", "fall", "spring", "abroad", "off"),
    "completed": ("took", "taken", "completed", "finished"),
    "in_progress": ("taking", "enrolled", "in progress"),
    "fixed": ("fix", "pin", "keep", "must take"),
    "skills": ("skill",),
    "interests": ("interest",),
    "avoid_topics": ("avoid",),
    "student_type": ("master", "undergrad"),
    "program": ("program", "major"),
    "college": ("college",),
    "year": ("year",),
    "confirm_items": ("prerequisite", "prereq", "confirm"),
    "unconfirm_items": ("prerequisite", "prereq", "confirm"),
}
_CODE_IN_TEXT = re.compile(r"\b[A-Z]{2,5} \d{4}\b")


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def is_start_over(text: str) -> bool:
    lowered = _norm(text)
    return any(phrase in lowered for phrase in START_OVER)


def quote_is_explicit(quote: str, message: str, field: str) -> bool:
    """BR-REV-5: the quote is in the message and names the changed field."""
    q = _norm(quote)
    if not q or q not in _norm(message):
        return False
    return any(keyword in q for keyword in FIELD_KEYWORDS.get(field, (field,)))


def turn_proposals(messages: list[BaseMessage]) -> list[RevisionProposal]:
    """Proposals from proposal tools called after the latest student message."""
    last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    return [
        m.artifact
        for m in messages[last_human + 1 :]
        if isinstance(m, ToolMessage)
        and m.name in PROPOSAL_TOOLS
        and isinstance(m.artifact, RevisionProposal)
    ]


def plan_text(plan: Plan | None) -> str:
    if plan is None:
        return "(no plan yet)"
    return "\n".join(
        f"{t}: {', '.join(c.code for c in plan.terms[t]) or '(empty)'}"
        for t in plan.ordered_terms()
    )


class RevisionService:
    def __init__(self, deps: GraphDeps, planning: PlanningService) -> None:
        self._deps = deps
        self._planning = planning
        self._checkpointer = InMemorySaver()

    def end_session(self, session_id: str) -> None:
        """Drop the conversation when the session ends (FR-1.7: nothing kept)."""
        self._checkpointer.delete_thread(session_id)

    def _ground(self, text: str) -> str:
        """BR-REV-9: remove course codes that are not in the snapshot."""
        codes = sorted(set(_CODE_IN_TEXT.findall(text)))
        if codes:
            for code in self._deps.grounding.filter_codes(codes, "chat").dropped:
                text = text.replace(code, "a course not in the catalog")
        return text

    async def handle_message(
        self, s: SessionState, session_id: str, text: str
    ) -> tuple[SessionState, RevisionView]:
        profile = require_profile(s)
        message = text.strip()
        if not 1 <= len(message) <= MAX_MESSAGE:
            raise ServiceInputError(f"Messages must be 1 to {MAX_MESSAGE} characters.")
        if is_start_over(message):
            return await self._replan(s)

        lo, hi = level_range(profile.student_type)
        ctx = ToolContext(
            catalog=self._deps.catalog,
            search=self._deps.search,
            chain_builder=self._deps.chain_builder,
            profile=profile,
            plan=s.plan,
            min_level=lo,
            max_level=hi,
        )
        system, data = load_prompt("revision_agent").render(
            {"skills": ", ".join(profile.skills) or "(none)", "plan": plan_text(s.plan)}
        )
        graph = build_revision_graph(
            self._deps, make_tools(ctx), f"{system}\n\n{data}", self._checkpointer
        )
        try:
            result: dict[str, Any] = await graph.ainvoke(
                {"messages": [HumanMessage(message)]},
                config={
                    "configurable": {"thread_id": session_id},
                    "recursion_limit": RECURSION_LIMIT,
                },
            )
        except GraphRecursionError as exc:
            raise ModelOutputError() from exc

        messages: list[BaseMessage] = result["messages"]
        last = messages[-1] if messages else None
        answer = self._ground(
            last.content if isinstance(last, AIMessage) and isinstance(last.content, str) else ""
        )
        proposals = turn_proposals(messages)

        if not proposals:
            return s, RevisionView(answer=answer, plan=s.plan)  # BR-REV-8
        if len(proposals) > 1:
            return s, RevisionView(answer=ONE_AT_A_TIME, plan=s.plan)  # BR-REV-4
        proposal = proposals[0]
        if proposal.kind == "replan":
            return await self._replan(s)
        if proposal.kind == "plan":
            return self._apply_plan_change(s, profile, proposal, answer)
        assert proposal.profile_change is not None
        if not quote_is_explicit(proposal.quote, message, proposal.profile_change.field):
            new = s.model_copy(update={"pending_profile_change": proposal})
            field = proposal.profile_change.field.replace("_", " ")
            ask = f"Do you want me to change your {field}? Please confirm."
            return new, RevisionView(answer=ask, plan=s.plan, needs_confirmation=True)
        return self._apply_profile_change(s, profile, proposal, answer)

    def confirm_profile_change(
        self, s: SessionState, accept: bool
    ) -> tuple[SessionState, RevisionView]:
        """Refinement R3: the student confirms or rejects a pending profile change."""
        profile = require_profile(s)
        pending = s.pending_profile_change
        if pending is None:
            raise StateError()
        cleared = s.model_copy(update={"pending_profile_change": None})
        if not accept:
            return cleared, RevisionView(answer="OK, nothing was changed.", plan=s.plan)
        return self._apply_profile_change(cleared, profile, pending, "Done.")

    async def _replan(self, s: SessionState) -> tuple[SessionState, RevisionView]:
        """FR-7.5: re-run Flow 1 with the same profile and skills."""
        new, view = await self._planning.create_plan(s)
        if isinstance(view, PlanView):
            return new, RevisionView(
                answer="I rebuilt your plan from scratch.", plan=view.plan, changed=True
            )
        return new, RevisionView(answer=view.summary, plan=s.plan, conflict=view)

    def _commit(
        self,
        s: SessionState,
        profile: StudentProfile,
        plan: Plan | None,
        answer: str,
        notes: tuple[str, ...],
    ) -> tuple[SessionState, RevisionView]:
        """Validate (and fix) the edited plan under the edited profile; keep the old on conflict."""
        catalog = self._deps.catalog
        if plan is not None:
            violations = validate_plan(plan, profile, catalog)
            if violations:
                rank = [r.code for r in s.ranked.recommendations] if s.ranked else []
                result = fix_plan(plan, violations, profile, catalog, rank_order=rank)
                if result.plan is None:
                    assert result.conflict is not None
                    view = RevisionView(
                        answer=f"I could not make that change: {result.conflict.summary}",
                        plan=s.plan,
                        conflict=conflict_view(result.conflict),
                    )
                    return s, view
                plan = result.plan
                notes += tuple(f"{n.code}: {n.action}" for n in result.changes)
            plan = annotate_plan(plan, profile, catalog)
        new = s.model_copy(update={"profile": profile, "plan": plan})
        if s.skill_map is not None and profile.skills != s.skill_map.names():
            reasons = {sk.name: sk.reason for sk in s.skill_map.skills}
            skills = tuple(Skill(name=n, reason=reasons.get(n, "")) for n in profile.skills)
            new = new.model_copy(
                update={"skill_map": s.skill_map.model_copy(update={"skills": skills})}
            )
        return new, RevisionView(answer=answer, plan=plan, changed=True, notes=notes)

    def _apply_plan_change(
        self, s: SessionState, profile: StudentProfile, proposal: RevisionProposal, answer: str
    ) -> tuple[SessionState, RevisionView]:
        """BR-REV-6."""
        assert proposal.plan_change is not None
        if s.plan is None:
            return s, RevisionView(answer="There is no plan yet. Create a plan first.")
        try:
            edit = apply_plan_change(s.plan, proposal.plan_change, profile, self._deps.catalog)
        except PlannerInputError as exc:
            return s, RevisionView(answer=exc.public_message, plan=s.plan)
        return self._commit(s, edit.profile, edit.plan, answer, tuple(edit.changed))

    def _apply_profile_change(
        self, s: SessionState, profile: StudentProfile, proposal: RevisionProposal, answer: str
    ) -> tuple[SessionState, RevisionView]:
        """BR-REV-7."""
        assert proposal.profile_change is not None
        try:
            new_profile = apply_profile_change(profile, proposal.profile_change)
        except PlannerInputError as exc:
            return s, RevisionView(answer=exc.public_message, plan=s.plan)
        return self._commit(s, new_profile, s.plan, answer, ())
