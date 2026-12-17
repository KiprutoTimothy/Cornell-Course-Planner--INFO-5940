"""Properties P-C22-1/2, P-C23-1 to 4, P-C26-1 to 3, P-C27-1/2 (business-logic-model.md 9).

Each property names its PBT-01 category in the docstring.
"""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from langchain_core.messages import AIMessage, BaseMessage

from course_planner.agent.errors import AgentError
from course_planner.agent.graph import (
    MAX_PICKED,
    after_validate,
    build_proposal,
    credits_of,
    pick_courses,
)
from course_planner.agent.models import (
    Skill,
    SkillMap,
    TermAssignment,
    merge_skills,
    normalize_name,
)
from course_planner.agent.prompt_library import CLOSE, OPEN, data_block, escape, load_prompt
from course_planner.agent.services import (
    ConstraintsForm,
    PlanView,
    RelaxChoice,
    SessionState,
    SkillEditForm,
)
from course_planner.agent.services.career import CareerService
from course_planner.agent.services.profile import ProfileService
from course_planner.agent.services.revision import FIELD_KEYWORDS, quote_is_explicit
from course_planner.agent.skills import SkillMapper, compare_sets
from course_planner.planner import (
    PlannerInputError,
    placeable_terms,
    plan_terms,
    rank_candidates,
    validate_plan,
)
from tests.support.fixture_catalog import reference_chain
from tests.support.strategies import ALL_CODES, profiles
from tests.unit.agent.fakes import (
    FakeSearch,
    ScriptedChatModel,
    assignments,
    fake_build_checklist,
    json_reply,
    make_gateway,
    reviewed,
)
from tests.unit.agent.scenario import (
    CATALOG,
    SKILLS,
    UNDER_MINIMUM,
    VALID,
    Rig,
    explained_all,
    planned_session,
    session,
)

CHAIN = reference_chain(CATALOG)
TERMS = ["SP27", "FA27", "SP28", "FA28"]
DELIMITER_PIECES = st.sampled_from(
    ["<", "<<", "<<<", ">", ">>", ">>>", " ", "\n", "x", "é", "<<<END"]
)
TEXTS = st.one_of(st.text(max_size=200), st.lists(DELIMITER_PIECES, max_size=30).map("".join))


# P-C22-1 Invariant ------------------------------------------------------------------------


def one_block(block: str) -> bool:
    return (
        block.count(f"{OPEN}DATA") == 1
        and block.count(f"{OPEN}END DATA{CLOSE}") == 1
        and block.count(OPEN) == 2
        and block.count(CLOSE) == 2
    )


@example("<<<<<")
@given(text=TEXTS)
def test_prompts_data_block_has_exactly_one_opening_and_one_closing_delimiter(text: str) -> None:
    """P-C22-1 (Invariant): untrusted text cannot add or remove a block delimiter."""
    assert one_block(data_block("goal", text))


@example(">>>>>")
@given(text=TEXTS)
def test_prompts_rendered_prompt_keeps_one_block_per_slot(text: str) -> None:
    """P-C22-1 (Invariant): the same holds for a whole rendered prompt."""
    _, user = load_prompt("assess_goal").render({"goal": text, "answers": text})
    assert user.count(f"{OPEN}DATA") == 2 and user.count(f"{OPEN}END DATA{CLOSE}") == 2
    assert user.count(OPEN) == 4 and user.count(CLOSE) == 4


# P-C22-2 Round-trip -----------------------------------------------------------------------


@given(text=TEXTS)
def test_prompts_escape_is_identity_without_delimiters(text: str) -> None:
    """P-C22-2 (Round-trip): text with no delimiter sequence is unchanged by escaping."""
    assume(OPEN not in text and CLOSE not in text)
    assert escape(text) == text


@example("<<<<<")
@given(text=TEXTS)
def test_prompts_escape_removes_delimiters_and_only_inserts_spaces(text: str) -> None:
    """P-C22-2 (Round-trip): escaping removes delimiters and changes nothing but spaces."""
    escaped = escape(text)
    assert OPEN not in escaped and CLOSE not in escaped
    assert escaped.replace(" ", "") == text.replace(" ", "")


@given(text=TEXTS)
def test_prompts_escape_only_inserts_spaces(text: str) -> None:
    """P-C22-2 (Round-trip): the escaped text equals the original once spaces are ignored."""
    assert escape(text).replace(" ", "") == text.replace(" ", "")


# P-C23-1, P-C23-2 -------------------------------------------------------------------------

NAMES = st.one_of(
    st.sampled_from(["SQL", "sql", " Python! ", "python", "data-science", "Data  Science", "!!!"]),
    st.text(alphabet="abcDEF  -!", min_size=1, max_size=12),
).filter(lambda n: n.strip())
SKILL_LISTS = st.lists(
    st.builds(Skill, name=NAMES, reason=st.text(alphabet="xyz ", max_size=8)), max_size=20
)


@given(items=SKILL_LISTS)
def test_skills_merge_gives_unique_names_and_keeps_first_reason(items: list[Skill]) -> None:
    """P-C23-1 (Invariant): unique normalized names, first reason kept, count never grows."""
    merged = merge_skills(items)
    keys = [normalize_name(s.name) for s in merged]
    assert len(set(keys)) == len(keys) and len(merged) <= len(items)
    for skill in merged:
        first = next(s for s in items if normalize_name(s.name) == normalize_name(skill.name))
        assert skill == first


@given(items=SKILL_LISTS)
def test_skills_merge_is_idempotent(items: list[Skill]) -> None:
    """P-C23-2 (Idempotence): merging twice equals merging once."""
    once = merge_skills(items)
    assert merge_skills(list(once)) == once


# P-C23-3 Invariant ------------------------------------------------------------------------

CAREER_MAPS = st.lists(
    st.lists(st.builds(Skill, name=NAMES), min_size=1, max_size=15), min_size=2, max_size=3
)


@given(skill_lists=CAREER_MAPS)
def test_skills_compare_sets_partition_all_normalized_names(skill_lists: list[list[Skill]]) -> None:
    """P-C23-3 (Invariant): shared and each only_in set are disjoint and cover every name."""
    maps = [
        SkillMap(career=f"career {i}", skills=tuple(skills), source="reviewed")
        for i, skills in enumerate(skill_lists)
    ]
    shared, only_in = compare_sets(maps)
    parts = [set(shared), *map(set, only_in.values())]
    for i, a in enumerate(parts):
        for b in parts[i + 1 :]:
            assert not a & b
    everything = {normalize_name(s.name) for skills in skill_lists for s in skills}
    assert set().union(*parts) == everything
    per_map = [{normalize_name(s.name) for s in skills} for skills in skill_lists]
    assert all(sum(n in names for names in per_map) >= 2 for n in shared)


# P-C23-4 Metamorphic ----------------------------------------------------------------------


@given(
    names=st.lists(
        st.sampled_from([*SKILLS, "statistics", "machine learning", "web visualization"]),
        min_size=1,
        max_size=6,
    ),
    taken=st.frozensets(st.sampled_from(ALL_CODES), max_size=6),
    extra=st.frozensets(st.sampled_from(ALL_CODES), max_size=6),
)
def test_skills_adding_completed_courses_never_uncovers_a_skill(
    names: list[str], taken: frozenset[str], extra: frozenset[str]
) -> None:
    """P-C23-4 (Invariant, metamorphic): more taken courses never reduce coverage."""
    mapper = SkillMapper(make_gateway(ScriptedChatModel()), reviewed("A"), FakeSearch(CATALOG))
    skills = [Skill(name=n) for n in names]
    levels = (1000, 4999)
    before = mapper.mark_covered(skills, taken, levels)
    after = mapper.mark_covered(skills, taken | extra, levels)
    assert all(a.covered for b, a in zip(before, after, strict=True) if b.covered)


# P-C26-1 Invariant ------------------------------------------------------------------------

ASSIGNMENTS = st.lists(
    st.tuples(st.sampled_from([*ALL_CODES, "ZZZ 9999", "QQ 0001"]), st.sampled_from(TERMS)),
    max_size=25,
)


@st.composite
def proposal_inputs(draw: st.DrawFn):  # type: ignore[no-untyped-def]
    profile = draw(profiles())
    horizon = plan_terms(profile.graduation_term)
    fixed_codes = draw(st.lists(st.sampled_from(ALL_CODES), unique=True, max_size=2))
    fixed = {c: draw(st.sampled_from(horizon)) for c in fixed_codes}
    pool = [c for c in ALL_CODES if c not in fixed]
    picked = draw(st.lists(st.sampled_from(pool), unique=True, max_size=8))
    return profile.model_copy(update={"fixed": fixed}), picked, draw(ASSIGNMENTS)


@given(data=proposal_inputs())
def test_graph_build_proposal_keeps_only_picked_codes_and_places_each_exactly_once(
    data: Any,
) -> None:
    """P-C26-1 (Invariant): grounding keeps picked codes; each picked code appears once."""
    profile, picked, pairs = data
    plan, dropped = build_proposal(
        TermAssignment.model_validate(assignments(pairs)), picked, profile, CATALOG, {}
    )
    assert sorted(plan.codes()) == sorted([*picked, *profile.fixed])
    assert set(dropped) == {c for c, _ in pairs if c not in picked}
    placeable = placeable_terms(profile)
    for term, courses in plan.terms.items():
        for course in courses:
            if course.fixed:
                assert term == profile.fixed[course.code]
            else:
                assert term in placeable


# P-C26-2 Invariant (stateful) -------------------------------------------------------------


@given(
    retries=st.integers(0, 3),
    invalid=st.lists(st.booleans(), min_size=1, max_size=10),
)
def test_graph_routing_never_allows_more_than_one_plus_retries_assignments(
    retries: int, invalid: list[bool]
) -> None:
    """P-C26-2 (Invariant, stateful): simulate validate/assign over random outcomes."""
    attempts, assign_calls, route = 0, 0, "assign"
    while route == "assign":
        assign_calls += 1
        attempts += 1
        failed = invalid[min(assign_calls, len(invalid)) - 1]
        route = after_validate(
            {"violations": [object()] if failed else [], "attempts": attempts}, retries
        )  # type: ignore[typeddict-item, list-item]
    assert assign_calls <= 1 + retries
    first_ok = next((i + 1 for i, bad in enumerate(invalid) if not bad), None)
    expected = "explain" if first_ok is not None and first_ok <= 1 + retries else "fix"
    assert route == expected


@given(
    attempts=st.integers(0, 10),
    retries=st.integers(0, 3),
    has_violations=st.booleans(),
)
def test_graph_after_validate_never_retries_past_the_limit(
    attempts: int, retries: int, has_violations: bool
) -> None:
    """P-C26-2 (Invariant): a retry route needs attempts below 1 + retries."""
    state: Any = {"violations": [object()] if has_violations else [], "attempts": attempts}
    route = after_validate(state, retries)
    assert (route == "assign") == (has_violations and attempts < 1 + retries)
    assert (route == "explain") == (not has_violations)


ASSIGN_OUTCOMES = {
    "valid": VALID,
    "under_minimum": UNDER_MINIMUM,
    "empty": assignments([]),
    "fabricated": assignments([("ZZZ 9999", "SP27")]),
}


def responder(outcomes: list[str], explain_ok: bool) -> Callable[[list[BaseMessage]], AIMessage]:
    calls = {"assign": 0}

    def reply(messages: list[BaseMessage]) -> AIMessage:
        if "Courses to place" in str(messages[-1].content):
            kind = outcomes[min(calls["assign"], len(outcomes) - 1)]
            calls["assign"] += 1
            return json_reply(ASSIGN_OUTCOMES[kind])
        return explained_all() if explain_ok else json_reply({"items": "bad"})

    return reply


@settings(max_examples=25)
@given(
    retries=st.integers(0, 3),
    outcomes=st.lists(st.sampled_from(sorted(ASSIGN_OUTCOMES)), min_size=1, max_size=5),
    explain_ok=st.booleans(),
)
def test_graph_end_to_end_makes_bounded_assign_calls_and_ends_valid_or_in_conflict(
    retries: int, outcomes: list[str], explain_ok: bool
) -> None:
    """P-C26-2 (Invariant, stateful): fake model draws valid and invalid outputs."""
    rig = Rig(placement_retries=retries)
    rig.queue(*[responder(outcomes, explain_ok)] * 40)
    state, view = asyncio.run(rig.planning.create_plan(session()))
    assigns = sum("Courses to place" in str(c[-1].content) for c in rig.model.calls)
    first_valid = next((i + 1 for i, k in enumerate(outcomes) if k == "valid"), None)
    assert assigns <= 1 + retries
    assert assigns == (min(first_valid, 1 + retries) if first_valid else 1 + retries)
    if isinstance(view, PlanView):
        assert not validate_plan(view.plan, state.profile, CATALOG)  # type: ignore[arg-type]
        assert state.conflict is None
    else:
        assert state.conflict is not None and view.options


# P-C26-3 Invariant ------------------------------------------------------------------------


@st.composite
def pick_inputs(draw: st.DrawFn):  # type: ignore[no-untyped-def]
    profile = draw(profiles(allow_no_placeable=True))
    names = draw(
        st.lists(
            st.sampled_from([*SKILLS, "statistics", "machine learning", "data science"]),
            min_size=1,
            max_size=6,
            unique=True,
        )
    )
    horizon = plan_terms(profile.graduation_term)
    fixed_codes = draw(st.lists(st.sampled_from(ALL_CODES), unique=True, max_size=2))
    fixed = {c: draw(st.sampled_from(horizon)) for c in fixed_codes if c not in profile.taken()}
    return profile.model_copy(update={"skills": names, "fixed": fixed})


@given(profile=pick_inputs())
def test_graph_pick_courses_stays_within_credit_maximum_and_placeable(profile: Any) -> None:
    """P-C26-3 (Invariant): never above the sum of credit_max, never a non-placeable course."""
    search = FakeSearch(CATALOG)
    hits = {s: search.query(s, 10, 1000, 4999) for s in profile.skills}
    ranked = rank_candidates(hits, profile, CATALOG, CHAIN, 0.7)
    picked = pick_courses(ranked, profile, CATALOG, CHAIN)
    by_code = {r.code: r for r in ranked.recommendations}
    max_total = profile.credit_max * len(placeable_terms(profile))
    fixed_credits = sum(credits_of(c, CATALOG) for c in profile.fixed)
    picked_credits = sum(credits_of(c, CATALOG) for c in picked)
    assert not picked or fixed_credits + picked_credits <= max_total
    assert all(by_code[c].placeable for c in picked if c in by_code)
    assert len(picked) == len(set(picked)) <= MAX_PICKED
    assert not set(picked) & (set(profile.fixed) | profile.taken())
    if not placeable_terms(profile):
        assert picked == []


# P-C27-1 Oracle ---------------------------------------------------------------------------

FIELDS = st.sampled_from(sorted(FIELD_KEYWORDS))
WORDS = ["credits", "graduate", "took", "fall", "skill", "I", "want", "to", "my", "the", "MATH"]


def oracle(quote: str, message: str, field: str) -> bool:
    q, m = " ".join(quote.lower().split()), " ".join(message.lower().split())
    return bool(q) and q in m and any(k in q for k in FIELD_KEYWORDS[field])


@given(
    field=FIELDS,
    message=st.text(max_size=80),
    quote=st.text(max_size=30),
)
def test_chat_quote_rule_is_sound_for_arbitrary_text(field: str, message: str, quote: str) -> None:
    """P-C27-1 (Oracle): acceptance matches the reference rule on arbitrary text."""
    assert quote_is_explicit(quote, message, field) == oracle(quote, message, field)


@given(
    field=FIELDS,
    words=st.lists(st.sampled_from(WORDS), min_size=1, max_size=12),
    data=st.data(),
)
def test_chat_quote_rule_accepts_slices_of_the_message_with_a_keyword(
    field: str, words: list[str], data: st.DataObject
) -> None:
    """P-C27-1 (Oracle): a slice of the message with a field keyword is accepted."""
    message = " ".join(words)
    start = data.draw(st.integers(0, len(words) - 1))
    end = data.draw(st.integers(start + 1, len(words)))
    piece = data.draw(st.sampled_from(["  ", " "])).join(words[start:end]).upper()
    expected = any(k in piece.lower() for k in FIELD_KEYWORDS[field])
    assert quote_is_explicit(piece, message, field) == expected
    assert not quote_is_explicit(piece + " zzz-not-there", message, field)


# P-C27-2 Invariant ------------------------------------------------------------------------

BAD_TEXT = st.one_of(st.text(max_size=2), st.text(min_size=201, max_size=230))
STATES = st.sampled_from(["empty", "session", "planned"])


def make_state(kind: str) -> SessionState:
    return {"empty": SessionState, "session": session, "planned": planned_session}[kind]()


@given(kind=STATES, text=BAD_TEXT, which=st.integers(0, 5))
def test_services_a_raising_method_leaves_the_session_state_unchanged(
    kind: str, text: str, which: int
) -> None:
    """P-C27-2 (Invariant): any service call that raises leaves the input state equal."""
    state = make_state(kind)
    snapshot = state.model_dump()
    rig = Rig()
    profile_svc = ProfileService(CATALOG, fake_build_checklist, frozenset({"CS"}))
    career = CareerService(SkillMapper(rig.deps.gateway, reviewed("A"), FakeSearch(CATALOG)))
    long_message = "x" * 2001
    calls: list[Callable[[], Any]] = [
        lambda: profile_svc.confirm_prerequisites(state, "not a code", ["CS 1110"], []),
        lambda: profile_svc.set_constraints(state, ConstraintsForm(fixed={"ZZZ 9999": "FA27"})),
        lambda: asyncio.run(career.submit_goal(state, text)),
        lambda: career.edit_skills(state, SkillEditForm(skills=())),
        lambda: asyncio.run(rig.planning.resolve_conflict(state, RelaxChoice(option=0))),
        lambda: asyncio.run(rig.revision.handle_message(state, "s", long_message)),
    ]
    with pytest.raises((AgentError, PlannerInputError)):
        calls[which]()
    assert state.model_dump() == snapshot and state == make_state(kind)
