"""Properties P-C19-1 to P-C19-4 (ranker) and P-C20-1 to P-C20-5 (editor, incl. stateful)."""

from dataclasses import dataclass

from hypothesis import assume, given
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from course_planner.planner import (
    PlanChange,
    PlannerInputError,
    ProfileChange,
    apply_plan_change,
    apply_profile_change,
    rank_candidates,
)
from course_planner.planner.models import HORIZON, Plan, StudentProfile, plan_terms
from course_planner.planner.validator import overlap_partners
from tests.support.fixture_catalog import reference_chain
from tests.support.strategies import (
    ALL_CODES,
    CATALOG,
    make_plan,
    make_profile,
    placement,
    profiles,
    valid_plans,
)

CHAIN = reference_chain(CATALOG)
SKILLS = ["python", "statistics", "logic", "ml", "web"]


@dataclass(frozen=True)
class Hit:
    code: str


hits_strategy = st.dictionaries(
    st.sampled_from(SKILLS),
    st.lists(st.sampled_from([*ALL_CODES, "ZZZ 9999"]), max_size=6),
    max_size=4,
)


def as_hits(mapping: dict[str, list[str]]) -> dict[str, list[Hit]]:
    return {skill: [Hit(c) for c in codes] for skill, codes in mapping.items()}


# P-C19-1 Invariant --------------------------------------------------------------------------
@given(hits_strategy, profiles())
def test_recommendations_exclude_taken_unknown_and_overlaps(
    mapping: dict[str, list[str]], profile: StudentProfile
) -> None:
    result = rank_candidates(as_hits(mapping), profile, CATALOG, CHAIN)
    taken = profile.taken()
    for rec in result.recommendations:
        assert rec.code not in taken
        assert CATALOG.has_course(rec.code)
        assert not overlap_partners(rec.code, taken, CATALOG)
        assert rec.skills_covered


# P-C19-2 Easy verification ------------------------------------------------------------------
@given(hits_strategy, profiles())
def test_recommendations_are_sorted_by_the_rank_key(
    mapping: dict[str, list[str]], profile: StudentProfile
) -> None:
    recs = rank_candidates(as_hits(mapping), profile, CATALOG, CHAIN).recommendations
    keys = [
        (-len(r.new_skills), r.avoided_topic is not None, r.missing_prereqs, r.code) for r in recs
    ]
    assert keys == sorted(keys)
    assert [r.rank for r in recs] == list(range(1, len(recs) + 1))


# P-C19-3 Commutativity ----------------------------------------------------------------------
@given(hits_strategy, profiles(), st.randoms())
def test_hit_order_does_not_change_ranking(
    mapping: dict[str, list[str]],
    profile: StudentProfile,
    rnd,  # type: ignore[no-untyped-def]
) -> None:
    shuffled = {s: rnd.sample(codes, len(codes)) for s, codes in mapping.items()}
    a = rank_candidates(as_hits(mapping), profile, CATALOG, CHAIN)
    b = rank_candidates(as_hits(shuffled), profile, CATALOG, CHAIN)
    assert a == b


# P-C19-4 Invariant --------------------------------------------------------------------------
@given(hits_strategy, profiles())
def test_placeable_recommendations_never_overlap(
    mapping: dict[str, list[str]], profile: StudentProfile
) -> None:
    recs = rank_candidates(as_hits(mapping), profile, CATALOG, CHAIN).recommendations
    placeable = frozenset(r.code for r in recs if r.placeable)
    for code in placeable:
        assert not overlap_partners(code, placeable, CATALOG)


# P-C20-1 Invariant (FR-7.4) -----------------------------------------------------------------
@st.composite
def plan_and_change(draw: st.DrawFn) -> tuple[StudentProfile, Plan, PlanChange]:
    """A valid plan and an edit that applies to it (generator quality, PBT-07)."""
    profile, plan = draw(valid_plans())
    inside = sorted(plan.codes())
    outside = sorted(c for c in ALL_CODES if c not in inside)
    terms = plan_terms(profile.graduation_term)
    action = draw(st.sampled_from(["move", "remove", "add", "set_credits", "swap"]))
    if action == "move":
        change = PlanChange(
            action="move", code=draw(st.sampled_from(inside)), term=draw(st.sampled_from(terms))
        )
    elif action == "remove":
        change = PlanChange(action="remove", code=draw(st.sampled_from(inside)))
    elif action == "add":
        change = PlanChange(
            action="add", code=draw(st.sampled_from(outside)), term=draw(st.sampled_from(terms))
        )
    elif action == "set_credits":
        code = draw(st.sampled_from(inside))
        info = CATALOG.courses[code]
        change = PlanChange(
            action="set_credits",
            code=code,
            credits=draw(st.integers(info.credits_min, info.credits_max)),
        )
    else:
        change = PlanChange(
            action="swap",
            old_code=draw(st.sampled_from(inside)),
            new_code=draw(st.sampled_from(outside)),
        )
    return profile, plan, change


def named(change: PlanChange) -> set[str]:
    return {c for c in (change.code, change.old_code, change.new_code) if c}


@given(plan_and_change())
def test_unnamed_courses_keep_term_and_credits(
    case: tuple[StudentProfile, Plan, PlanChange],
) -> None:
    profile, plan, change = case
    result = apply_plan_change(plan, change, profile, CATALOG)
    before, after = placement(plan), placement(result.plan)
    for code, where in before.items():
        if code not in named(change):
            assert after[code] == where


# P-C20-2 Round-trip -------------------------------------------------------------------------
@given(valid_plans(), st.sampled_from(ALL_CODES), st.data())
def test_add_then_remove_returns_original(
    pair: tuple[StudentProfile, Plan], code: str, data: st.DataObject
) -> None:
    profile, plan = pair
    assume(code not in plan.codes())
    term = data.draw(st.sampled_from(sorted(plan.terms)))
    added = apply_plan_change(
        plan, PlanChange(action="add", code=code, term=term), profile, CATALOG
    )
    removed = apply_plan_change(
        added.plan, PlanChange(action="remove", code=code), added.profile, CATALOG
    )
    assert removed.plan == plan
    assert removed.profile == profile


# P-C20-3 Idempotence ------------------------------------------------------------------------
@given(valid_plans(), st.data())
def test_move_to_current_term_and_double_confirm_change_nothing(
    pair: tuple[StudentProfile, Plan], data: st.DataObject
) -> None:
    profile, plan = pair
    code = data.draw(st.sampled_from(plan.codes()))
    term = placement(plan)[code][0]
    moved = apply_plan_change(
        plan, PlanChange(action="move", code=code, term=term), profile, CATALOG
    )
    assert moved.plan == plan
    once = apply_profile_change(
        profile, ProfileChange(field="confirm_items", course=code, items=("clause-a", "CS 2800"))
    )
    twice = apply_profile_change(
        once, ProfileChange(field="confirm_items", course=code, items=("clause-a", "CS 2800"))
    )
    assert once == twice


# P-C20-4 Round-trip -------------------------------------------------------------------------
@given(
    st.sampled_from(ALL_CODES),
    st.lists(
        st.sampled_from(ALL_CODES) | st.from_regex(r"\Aclause-[a-z]{1,8}\Z"),
        min_size=1,
        max_size=4,
        unique=True,
    ),
)
def test_confirm_then_unconfirm_returns_original(course: str, items: list[str]) -> None:
    start = make_profile()
    confirmed = apply_profile_change(
        start, ProfileChange(field="confirm_items", course=course, items=tuple(items))
    )
    back = apply_profile_change(
        confirmed, ProfileChange(field="unconfirm_items", course=course, items=tuple(items))
    )
    assert back == start


# P-C20-5 Stateful (PBT-06, FR-7.6) ----------------------------------------------------------
class EditSequence(RuleBasedStateMachine):
    """Random accepted edits keep every earlier choice that a later edit did not name."""

    def __init__(self) -> None:
        super().__init__()
        self.profile = make_profile()
        self.plan: Plan = make_plan(
            {
                "SP27": ["CS 1110"],
                "FA27": ["MATH 1920"],
                "SP28": ["STSCI 2150"],
                "FA28": ["INFO 1998"],
            }
        )
        self.model: dict[str, tuple[str, int]] = placement(self.plan)

    def _apply(self, change: PlanChange) -> bool:
        try:
            result = apply_plan_change(self.plan, change, self.profile, CATALOG)
        except PlannerInputError:
            return False
        self.plan, self.profile = result.plan, result.profile
        return True

    @rule(code=st.sampled_from(ALL_CODES), term=st.sampled_from(list(HORIZON)))
    def add(self, code: str, term: str) -> None:
        if self._apply(PlanChange(action="add", code=code, term=term)):
            info = CATALOG.courses[code]
            self.model[code] = (term, info.credits_min)

    @precondition(lambda self: bool(self.model))
    @rule(data=st.data(), term=st.sampled_from(list(HORIZON)))
    def move(self, data: st.DataObject, term: str) -> None:
        code = data.draw(st.sampled_from(sorted(self.model)))
        if self._apply(PlanChange(action="move", code=code, term=term)):
            self.model[code] = (term, self.model[code][1])

    @precondition(lambda self: bool(self.model))
    @rule(data=st.data())
    def remove(self, data: st.DataObject) -> None:
        code = data.draw(st.sampled_from(sorted(self.model)))
        if self._apply(PlanChange(action="remove", code=code)):
            del self.model[code]

    @precondition(lambda self: bool(self.model))
    @rule(data=st.data(), credits=st.integers(1, 4))
    def set_credits(self, data: st.DataObject, credits: int) -> None:
        code = data.draw(st.sampled_from(sorted(self.model)))
        if self._apply(PlanChange(action="set_credits", code=code, credits=credits)):
            self.model[code] = (self.model[code][0], credits)

    @invariant()
    def earlier_choices_are_kept(self) -> None:
        assert placement(self.plan) == self.model


TestEditSequence = EditSequence.TestCase
