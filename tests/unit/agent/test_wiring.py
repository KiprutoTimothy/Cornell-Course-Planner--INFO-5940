"""The U4 ports match the real U2 functions (swap-in check, code summary section 4)."""

from course_planner.agent.wiring import chain_builder_from
from course_planner.prereq import build_chain
from tests.support.fixture_catalog import standard_catalog


def test_wiring_chain_builder_uses_real_u2_build_chain() -> None:
    catalog = standard_catalog()
    chain = chain_builder_from(build_chain, catalog)
    assert chain("CS 3110", frozenset({"CS 1110"})) == frozenset({"CS 2110", "CS 2800"})
    assert chain("CS 2110", frozenset({"CS 1110"})) == frozenset()
