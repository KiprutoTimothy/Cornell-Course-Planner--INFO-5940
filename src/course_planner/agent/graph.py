"""C26 Planning Graph: first-plan graph and chat-revision graph (business-logic-model.md 6, 7).

First plan (F3:A): search, rank, code picks courses, the LLM assigns terms, ground, validate,
retry up to `placement_retries`, fix, one batched explanation call. Only a plan with no
violations or a `PlanConflict` leaves the graph (RP-3, FR-6.7).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from course_planner.agent.config import AgentConfig
from course_planner.agent.errors import ModelOutputError, ModelUnavailableError
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import Assignment, ExplanationBatch, TermAssignment
from course_planner.agent.ports import CatalogReader, GroundingPort, SearchHitInfo, SearchPort
from course_planner.agent.prompt_library import load_prompt
from course_planner.planner import (
    ChainBuilder,
    Plan,
    PlanChangeNote,
    PlanConflict,
    PlannedCourse,
    RankResult,
    StudentProfile,
    Violation,
    annotate_plan,
    fix_plan,
    offering_status,
    placeable_terms,
    plan_terms,
    rank_candidates,
    validate_plan,
)
from course_planner.planner.models import TermType, term_type
from course_planner.planner.validator import rule_codes
from course_planner.prereq import Status

SEARCH_TOP_K = 10
PICKED_PER_TERM = 5  # BR-PLN-4: a full-time load is 4 to 5 courses a term
MAX_PICKED = PICKED_PER_TERM * 4  # the 4-term horizon (FR-6.1)
RECURSION_LIMIT = 25
REPICK_ROUNDS = 3  # BR-PLN-11: re-picks after the Fixer cannot place picked courses
_CODE_IN_TEXT = re.compile(r"\b[A-Z]{2,5} \d{4}\b")


@dataclass(frozen=True)
class GraphDeps:
    gateway: LLMGateway
    catalog: CatalogReader
    search: SearchPort
    grounding: GroundingPort
    chain_builder: ChainBuilder
    config: AgentConfig


class PlanningState(TypedDict, total=False):
    profile: StudentProfile
    career: str
    levels: tuple[int, int]
    hits_by_skill: dict[str, Sequence[SearchHitInfo]]
    ranked: RankResult
    picked: list[str]
    proposal: Plan
    violations: list[Violation]
    attempts: int
    plan: Plan
    conflict: PlanConflict
    fixer_changes: list[PlanChangeNote]


# Pure steps (property-tested) -------------------------------------------------------------


def credits_of(code: str, catalog: CatalogReader) -> int:
    info = catalog.get_course(code)
    return info.credits_min if info else 0  # BR-CRD-5: start at the catalog minimum


def pick_courses(
    ranked: RankResult,
    profile: StudentProfile,
    catalog: CatalogReader,
    chain_builder: ChainBuilder,
    exclude: frozenset[str] = frozenset(),
) -> list[str]:
    """BR-PLN-4: code chooses the courses to place, in rank order.

    Picks until credits reach the middle of the credit range in every placeable term, so the
    Fixer has slack to meet each term's minimum. A course comes with its missing prerequisite
    chain and its untaken corequisites (change 2026-12-16, business-rules.md BR-PLN-4).

    Change 2026-12-17 (Build and Test, live run): at most 5 courses per placeable term (was
    15 in total, which stopped every 12-credit, 4-term profile just above the minimum), and
    picking goes on past the total target while fall or spring terms lack courses offered in
    that kind of term, taking only courses that help the short kind.

    Change 2026-12-17 (second live rerun): a course in a bundle may not overlap a taken course
    (it overlapped only picked and fixed ones before), and `exclude` names courses that are
    never picked, alone or in a bundle (BR-PLN-11 re-picks).
    """
    terms = placeable_terms(profile)
    target = (profile.credit_min + profile.credit_max) * len(terms) // 2
    max_total = profile.credit_max * len(terms)
    cap = min(MAX_PICKED, PICKED_PER_TERM * len(terms))
    latest = catalog.latest_term()
    kinds = {term_type(t) for t in terms}
    per_kind = (profile.credit_min + profile.credit_max) // 2
    kind_target = {k: per_kind * sum(term_type(t) == k for t in terms) for k in kinds}
    kind_total = dict.fromkeys(kinds, 0)
    kind_room = {k: profile.credit_max * sum(term_type(t) == k for t in terms) for k in kinds}
    only_total = dict.fromkeys(kinds, 0)  # credits that can go in this kind of term only
    soft_max = (target + max_total) // 2  # past the target, keep room for the Fixer
    total = sum(credits_of(code, catalog) for code in profile.fixed)
    taken = profile.taken()
    picked: list[str] = []

    def offered_in(code: str) -> set[TermType]:
        history = catalog.offering_terms(code)
        sample = {term_type(t): t for t in terms}
        return {
            k
            for k, t in sample.items()
            if offering_status(code, t, history, latest).status != "wrong_term"
        }

    def short_kinds() -> set[TermType]:
        return {k for k in kinds if kind_total[k] < kind_target[k]}

    def clashes(code: str) -> bool:
        others = (set(picked) | set(profile.fixed) | taken) - {code}
        own = catalog.forbidden_overlaps(code)
        return any(o in own or code in catalog.forbidden_overlaps(o) for o in others)

    def coreqs(codes: list[str]) -> set[str]:
        out: set[str] = set()
        for c in codes:
            stored = catalog.get_rule(c, "corequisite")
            out |= rule_codes(stored.rule if stored else None)
        return out

    def count(codes: list[str]) -> None:
        for c in codes:
            ks = offered_in(c)
            for k in ks:
                kind_total[k] += credits_of(c, catalog)
            if len(ks) == 1:
                only_total[next(iter(ks))] += credits_of(c, catalog)

    def overfills(codes: list[str]) -> bool:
        """Courses offered in one kind of term only must fit in those terms' maximum."""
        extra = dict.fromkeys(kinds, 0)
        for c in codes:
            ks = offered_in(c)
            if len(ks) == 1:
                extra[next(iter(ks))] += credits_of(c, catalog)
        return any(only_total[k] + extra[k] > kind_room[k] for k in kinds)

    count(list(profile.fixed))
    for rec in ranked.recommendations:
        if len(picked) >= cap or (total >= target and not short_kinds()):
            break
        code = rec.code
        if (
            not rec.placeable
            or rec.overlaps_with
            or code in picked
            or code in profile.fixed
            or code in exclude
        ):
            continue
        if total >= target and not offered_in(code) & short_kinds():
            continue  # past the total target, only courses that help a short kind of term
        needed: set[str] = set()
        if rec.verdict.status is Status.NOT_MET:
            needed = set(chain_builder(code, taken))
        needed |= coreqs([code, *needed])
        needed -= taken | set(picked) | set(profile.fixed) | {code}
        if needed & exclude or not all(catalog.has_course(m) for m in needed):
            continue
        bundle = [*sorted(needed), code]
        added = sum(credits_of(c, catalog) for c in bundle)
        if (
            total + added > (soft_max if total >= target else max_total)
            or len(picked) + len(bundle) > cap
            or any(clashes(c) for c in bundle)
            or overfills(bundle)
        ):
            continue
        picked.extend(bundle)
        total += added
        count(bundle)
    return picked


def after_validate(state: PlanningState, retries: int) -> Literal["explain", "assign", "fix"]:
    """Route after validation: done, retry the term assignment, or hand over to the Fixer."""
    if not state.get("violations"):
        return "explain"
    if state.get("attempts", 0) < 1 + retries:
        return "assign"
    return "fix"


def after_fix(state: PlanningState) -> Literal["explain", "conflict"]:
    return "conflict" if state.get("conflict") is not None else "explain"


def skills_by_code(ranked: RankResult) -> dict[str, list[str]]:
    return {r.code: list(r.skills_covered) for r in ranked.recommendations}


def repick_proposal(
    proposal: Plan,
    picked: Sequence[str],
    profile: StudentProfile,
    catalog: CatalogReader,
    skills: dict[str, list[str]],
) -> Plan:
    """BR-PLN-11: a new proposal for a re-pick, with no new LLM call.

    Courses picked before keep their proposed term; new picks start in the first placeable
    term and the Fixer moves them.
    """
    kept = TermAssignment(
        assignments=[
            Assignment(code=c.code, term=term)
            for term in proposal.ordered_terms()
            for c in proposal.terms[term]
            if not c.fixed and c.code in set(picked)
        ][:40]
    )
    plan, _ = build_proposal(kept, picked, profile, catalog, skills)
    return plan


def build_proposal(
    assignment: TermAssignment,
    picked: Sequence[str],
    profile: StudentProfile,
    catalog: CatalogReader,
    skills: dict[str, list[str]],
) -> tuple[Plan, list[str]]:
    """BR-PLN-5 and BR-PLN-6: fixed courses by code, picked courses where the LLM put them.

    Returns the plan and the assigned codes that were not picked (dropped).
    """
    placeable = placeable_terms(profile)
    terms: dict[str, list[PlannedCourse]] = {t: [] for t in plan_terms(profile.graduation_term)}

    def entry(code: str, fixed: bool = False) -> PlannedCourse:
        info = catalog.get_course(code)
        low = info.credits_min if info else 0
        high = info.credits_max if info else 0
        return PlannedCourse(
            code=code,
            credits=low,
            credits_min=low,
            credits_max=high,
            skills=skills.get(code, []),
            fixed=fixed,
        )

    for code, term in profile.fixed.items():
        terms.setdefault(term, []).append(entry(code, fixed=True))
    wanted = set(picked)
    placed: set[str] = set()
    dropped: list[str] = []
    for item in assignment.assignments:
        if item.code not in wanted:
            dropped.append(item.code)
        elif item.code not in placed and item.term in placeable:
            terms[item.term].append(entry(item.code))
            placed.add(item.code)
    for code in picked:
        if code not in placed and placeable:
            terms[placeable[0]].append(entry(code))
    return Plan(terms=terms), dropped


def template_explanation(course: PlannedCourse, career: str) -> str:
    skills = ", ".join(course.skills) or "your mapped skills"
    status = course.verdict.status.value if course.verdict else "not checked"
    return f"{course.code} builds {skills} for {career}. Prerequisites: {status}."[:400]


def needed_for(code: str, others: Sequence[str], catalog: CatalogReader) -> list[str]:
    """Planned courses whose prerequisite or corequisite rule names `code` (BR-PLN-8)."""
    out = []
    for other in others:
        if other == code:
            continue
        kinds: tuple[Literal["prerequisite", "corequisite"], ...] = ("prerequisite", "corequisite")
        for kind in kinds:
            stored = catalog.get_rule(other, kind)
            if code in rule_codes(stored.rule if stored else None):
                out.append(f"{kind} for {other}")
                break
    return out


def bundle_explanation(course: PlannedCourse, needed: Sequence[str]) -> str:
    """BR-PLN-8: a course added to a bundle has no mapped skill; say which course needs it."""
    status = course.verdict.status.value if course.verdict else "not checked"
    why = ", ".join(needed) if needed else "a course in your plan"
    return f"{course.code} is in the plan as the {why}. Prerequisites: {status}."[:400]


def check_explanation(text: str, course: PlannedCourse, grounding: GroundingPort) -> str | None:
    """BR-PLN-8: names a mapped skill; other course codes are grounded and unknown ones removed."""
    others = [c for c in _CODE_IN_TEXT.findall(text) if c != course.code]
    if others:
        for code in grounding.filter_codes(others, "explain").dropped:
            text = text.replace(code, "")
    lowered = text.lower()
    if not any(skill.lower() in lowered for skill in course.skills):
        return None
    return " ".join(text.split())


# Planning graph ---------------------------------------------------------------------------


def build_planning_graph(
    deps: GraphDeps, entry: Literal["search", "assign"] = "search"
) -> CompiledStateGraph[PlanningState]:
    """First-plan graph. `entry="assign"` re-enters after a relaxed conflict (BR-CON-4)."""
    catalog, gateway = deps.catalog, deps.gateway

    def search(state: PlanningState) -> PlanningState:
        lo, hi = state["levels"]
        hits = {
            skill: deps.search.query(skill, SEARCH_TOP_K, lo, hi)
            for skill in state["profile"].skills
        }
        return {"hits_by_skill": hits}

    def rank(state: PlanningState) -> PlanningState:
        ranked = rank_candidates(
            state["hits_by_skill"],
            state["profile"],
            catalog,
            deps.chain_builder,
            deps.config.avoid_similarity_threshold,
        )
        return {"ranked": ranked}

    def pick(state: PlanningState) -> PlanningState:
        return {
            "picked": pick_courses(state["ranked"], state["profile"], catalog, deps.chain_builder),
            "attempts": 0,
        }

    async def assign(state: PlanningState) -> PlanningState:
        profile, picked = state["profile"], state["picked"]
        lines = []
        for code in picked:
            offered = ", ".join(sorted({term_type(t) for t in catalog.offering_terms(code)}))
            stored = catalog.get_rule(code, "prerequisite")
            needs = ", ".join(sorted(rule_codes(stored.rule if stored else None))) or "none"
            lines.append(
                f"{code} | {credits_of(code, catalog)} credits | offered: {offered or 'unknown'}"
                f" | requires: {needs}"
            )
        violations = state.get("violations") or []
        assignment = await gateway.structured(
            load_prompt("assign_terms"),
            {
                "courses": "\n".join(lines) or "(none)",
                "terms": ", ".join(placeable_terms(profile)),
                "credit_range": f"{profile.credit_min} to {profile.credit_max}",
                "fixed": "\n".join(f"{c} in {t}" for c, t in profile.fixed.items()) or "(none)",
                "violations": "\n".join(v.detail for v in violations) or "(none)",
            },
            TermAssignment,
        )
        plan, dropped = build_proposal(
            assignment, picked, profile, catalog, skills_by_code(state["ranked"])
        )
        if dropped:
            deps.grounding.filter_codes(dropped, "assign_terms")  # logs fabrication events
        return {"proposal": plan, "attempts": state.get("attempts", 0) + 1}

    def validate(state: PlanningState) -> PlanningState:
        return {"violations": validate_plan(state["proposal"], state["profile"], catalog)}

    def fix(state: PlanningState) -> PlanningState:
        profile, ranked = state["profile"], state["ranked"]
        rank_order = [r.code for r in ranked.recommendations]
        proposal, violations, picked = state["proposal"], state["violations"], state["picked"]
        excluded: frozenset[str] = frozenset()
        result = fix_plan(proposal, violations, profile, catalog, rank_order=rank_order)
        # BR-PLN-11: picked courses the Fixer cannot place are code's choices, not the
        # student's. Exclude them, pick again from the ranked list and repair again.
        for _ in range(REPICK_ROUNDS):
            if result.plan is not None or result.conflict is None:
                break
            unplaced = frozenset(result.conflict.unplaced) - set(profile.fixed)
            if not unplaced:
                break
            excluded |= unplaced
            picked = pick_courses(ranked, profile, catalog, deps.chain_builder, excluded)
            proposal = repick_proposal(proposal, picked, profile, catalog, skills_by_code(ranked))
            violations = validate_plan(proposal, profile, catalog)
            result = fix_plan(proposal, violations, profile, catalog, rank_order=rank_order)
        if result.plan is None:
            assert result.conflict is not None
            return {"conflict": result.conflict}
        if validate_plan(result.plan, state["profile"], catalog):
            raise RuntimeError("fix_plan returned a plan with violations (U3 contract)")
        return {
            "picked": picked,
            "proposal": result.plan,
            "violations": [],
            "fixer_changes": list(result.changes),
        }

    async def explain(state: PlanningState) -> PlanningState:
        profile, career = state["profile"], state.get("career", "your career")
        plan = annotate_plan(state["proposal"], profile, catalog)
        all_courses = [c for t in plan.ordered_terms() for c in plan.terms[t]]
        codes = [c.code for c in all_courses]
        # Courses with no mapped skill (bundle members) skip the LLM call: BR-PLN-8 would
        # reject any text for them, since it must name a mapped skill.
        courses = [c for c in all_courses if c.skills]
        texts: dict[str, str] = {}

        def text_for(c: PlannedCourse) -> str:
            if not c.skills and not c.fixed:
                return bundle_explanation(c, needed_for(c.code, codes, catalog))
            text = texts.get(c.code)
            checked = check_explanation(text, c, deps.grounding) if text is not None else None
            return checked or template_explanation(c, career)

        if courses:
            try:
                batch = await gateway.structured(
                    load_prompt("explain_courses"),
                    {
                        "career": career,
                        "courses": "\n".join(
                            f"{c.code} | {_title(c.code, catalog)} | skills: {', '.join(c.skills)}"
                            f" | prerequisites: {c.verdict.status.value if c.verdict else 'n/a'}"
                            for c in courses
                        ),
                    },
                    ExplanationBatch,
                )
                texts = {item.code: item.text for item in batch.items}
            except (ModelOutputError, ModelUnavailableError):
                texts = {}  # BR-PLN-9: degrade to templates, never fail the plan
        explained = {
            term: [c.model_copy(update={"explanation": text_for(c)}) for c in plan.terms[term]]
            for term in plan.ordered_terms()
        }
        return {"plan": Plan(terms=explained)}

    def conflict(state: PlanningState) -> PlanningState:
        return {}

    retries = deps.config.placement_retries
    graph = StateGraph(PlanningState)
    graph.add_node("search", search)
    graph.add_node("rank", rank)
    graph.add_node("pick", pick)
    graph.add_node("assign", assign)
    graph.add_node("validate", validate)
    graph.add_node("fix", fix)
    graph.add_node("explain", explain)
    graph.add_node("conflict", conflict)
    graph.add_edge(START, entry)
    graph.add_edge("search", "rank")
    graph.add_edge("rank", "pick")
    graph.add_edge("pick", "assign")
    graph.add_edge("assign", "validate")
    graph.add_conditional_edges("validate", lambda s: after_validate(s, retries))
    graph.add_conditional_edges("fix", after_fix)
    graph.add_edge("explain", END)
    graph.add_edge("conflict", END)
    return graph.compile()


def _title(code: str, catalog: CatalogReader) -> str:
    info = catalog.get_course(code)
    return info.title if info else code


# Revision graph ---------------------------------------------------------------------------


def build_revision_graph(
    deps: GraphDeps, tools: list[BaseTool], system: str, checkpointer: InMemorySaver
) -> CompiledStateGraph[MessagesState]:
    """Agent node plus ToolNode, looping while the model calls tools (Q11:A).

    The tools are bound to this message's read-only `ToolContext`, so the graph is compiled per
    message; the conversation persists in `checkpointer` under `thread_id` = session ID.
    """
    model = deps.gateway.chat_model().bind_tools(tools)

    async def agent(state: MessagesState) -> dict[str, list[AnyMessage]]:
        messages: list[AnyMessage] = [SystemMessage(system), *state["messages"]]
        reply = await deps.gateway.invoke_chat(model, messages)
        return {"messages": [reply]}  # type: ignore[list-item]

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
