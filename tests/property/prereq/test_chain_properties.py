"""Property-based tests for C13 (P-C13-1 to P-C13-5, business-logic-model.md section 9)."""

from itertools import combinations

from hypothesis import given
from hypothesis import strategies as st

from course_planner.prereq import (
    ChainCourse,
    ChainGroup,
    ChainNode,
    PrereqChain,
    Status,
    build_chain,
    codes_in_rule,
    evaluate_stored,
)
from tests.support.prereq_strategies import Catalog, acyclic_catalogs, any_catalogs


def nodes(node: ChainNode) -> list[ChainNode]:
    found: list[ChainNode] = [node]
    if isinstance(node, ChainCourse) and node.requirement is not None:
        found += nodes(node.requirement)
    if isinstance(node, ChainGroup):
        for item in node.items:
            found += nodes(item)
    return found


def all_codes(catalog: Catalog) -> list[str]:
    named = {code for stored in catalog.table.values() for code in codes_in_rule(stored.rule)}
    return sorted(set(catalog.codes) | named)


def not_blocked(catalog: Catalog, code: str, have: frozenset[str]) -> bool:
    return evaluate_stored(catalog.rule_for(code), have).status is not Status.NOT_MET


def brute_force_minimum(catalog: Catalog, taken: frozenset[str]) -> int:
    """Smallest set S of untaken courses so the target and every course in S are not Not met
    against taken plus S (the oracle for P-C13-3)."""
    universe = [c for c in all_codes(catalog) if c not in taken and c != catalog.target]
    for size in range(len(universe) + 1):
        for chosen in combinations(universe, size):
            have = taken | frozenset(chosen)
            if not_blocked(catalog, catalog.target, have) and all(
                not_blocked(catalog, code, have) for code in chosen
            ):
                return size
    raise AssertionError("taking every course always works on an acyclic catalog")


@st.composite
def catalog_and_taken(draw: st.DrawFn, max_codes: int = 7) -> tuple[Catalog, frozenset[str]]:
    catalog = draw(acyclic_catalogs(max_codes=max_codes))
    pool = [c for c in all_codes(catalog) if c != catalog.target]
    taken = frozenset(draw(st.lists(st.sampled_from(pool), max_size=3))) if pool else frozenset()
    return catalog, taken


def chain_of(catalog: Catalog, taken: frozenset[str]) -> PrereqChain:
    return build_chain(catalog.target, taken, catalog.rule_for)


@given(case=catalog_and_taken())
def test_p_c13_1_missing_never_has_target_or_taken(case: tuple[Catalog, frozenset[str]]) -> None:
    catalog, taken = case
    chain = chain_of(catalog, taken)
    assert catalog.target not in chain.missing_courses
    assert chain.missing_courses.isdisjoint(taken)


@given(case=catalog_and_taken())
def test_p_c13_2_taking_the_missing_courses_unblocks_the_whole_path(
    case: tuple[Catalog, frozenset[str]],
) -> None:
    catalog, taken = case
    chain = chain_of(catalog, taken)
    have = taken | chain.missing_courses
    assert not chain.has_cycle and not chain.truncated
    assert not_blocked(catalog, catalog.target, have)
    assert all(not_blocked(catalog, code, have) for code in chain.missing_courses)


@given(case=catalog_and_taken(max_codes=6))
def test_p_c13_3_missing_path_is_as_short_as_brute_force(
    case: tuple[Catalog, frozenset[str]],
) -> None:
    catalog, taken = case
    assert len(chain_of(catalog, taken).missing_courses) == brute_force_minimum(catalog, taken)


@given(case=catalog_and_taken(), extra=st.integers(min_value=0, max_value=10))
def test_p_c13_4_more_taken_never_lengthens_the_path(
    case: tuple[Catalog, frozenset[str]], extra: int
) -> None:
    catalog, taken = case
    pool = [c for c in all_codes(catalog) if c != catalog.target]
    more = taken | {pool[extra % len(pool)]} if pool else taken
    assert len(chain_of(catalog, more).missing_courses) <= len(
        chain_of(catalog, taken).missing_courses
    )


@given(catalog=any_catalogs(), pick=st.integers(min_value=0, max_value=10))
def test_p_c13_5_any_catalog_terminates_and_marks_the_path(catalog: Catalog, pick: int) -> None:
    target = catalog.codes[pick % len(catalog.codes)]
    taken = frozenset(catalog.codes[: pick % 3])
    chain = build_chain(target, taken - {target}, catalog.rule_for)
    assert chain.missing_courses.isdisjoint(taken)
    assert target not in chain.missing_courses
    marked = {n.code for n in nodes(chain.root) if isinstance(n, ChainCourse) and n.on_path}
    assert marked == chain.missing_courses
