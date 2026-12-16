"""C16 Offering and Credit Rules: example-based tests (US-6.1, US-6.2)."""

import pytest

from course_planner.planner.terms import (
    extension_term,
    offering_status,
    overlaps,
    placeable_terms,
    plan_terms,
    recent_window,
    term_credits,
)
from tests.support.strategies import CATALOG, course, make_profile


@pytest.mark.parametrize(
    ("graduation", "expected"),
    [
        ("SP27", ["SP27"]),
        ("FA27", ["SP27", "FA27"]),
        ("FA28", ["SP27", "FA27", "SP28", "FA28"]),
        ("SP30", ["SP27", "FA27", "SP28", "FA28"]),  # capped at FA28
    ],
)
def test_plan_terms_end_at_earlier_of_graduation_and_fa28(
    graduation: str, expected: list[str]
) -> None:
    assert plan_terms(graduation) == expected


def test_placeable_terms_skip_blocked_terms() -> None:  # US-1.3
    profile = make_profile(unavailable_terms=frozenset({"FA27"}))
    assert placeable_terms(profile) == ["SP27", "SP28", "FA28"]


def test_extension_term_is_next_unblocked_term_after_graduation() -> None:
    assert extension_term(make_profile(graduation_term="FA27")) == "SP28"
    blocked = make_profile(graduation_term="FA27", unavailable_terms=frozenset({"SP28"}))
    assert extension_term(blocked) == "FA28"


def test_extension_term_is_none_at_the_four_term_limit() -> None:  # US-6.3
    assert extension_term(make_profile(graduation_term="FA28")) is None


def test_recent_window_is_two_years() -> None:
    assert recent_window("FA26") == {"SP25", "FA25", "SP26", "FA26"}
    assert recent_window("SP26") == {"FA24", "SP25", "FA25", "SP26"}
    with pytest.raises(ValueError):
        recent_window("SU26")


def test_offering_fall_only_course_is_wrong_in_spring() -> None:  # US-6.2
    status = offering_status("ORIE 3500", "SP28", CATALOG.offering_terms("ORIE 3500"), "FA26")
    assert status.status == "wrong_term"
    assert status.term_types_seen == {"fall"}
    ok = offering_status("ORIE 3500", "FA27", CATALOG.offering_terms("ORIE 3500"), "FA26")
    assert ok.status == "ok"


def test_offering_not_recent_is_uncertain_with_reason() -> None:  # US-6.2
    status = offering_status("INFO 4940", "SP28", CATALOG.offering_terms("INFO 4940"), "FA26")
    assert (status.status, status.reason, status.last_offered) == (
        "uncertain",
        "not_recent",
        "SP22",
    )


def test_offering_no_history_is_uncertain_in_any_term() -> None:  # Q4:A
    for term in ("SP27", "FA27"):
        status = offering_status("BTRY 3010", term, [], "FA26")
        assert (status.status, status.reason) == ("uncertain", "no_history")


def test_offering_ignores_summer_terms() -> None:
    status = offering_status("X", "FA27", ["SU25"], "FA26")
    assert status.reason == "no_history"


def test_term_credits_sums_including_pinned() -> None:
    assert term_credits([course("CS 2110"), course("INFO 1998", fixed=True)]) == 5


def test_overlaps_are_symmetric_and_include_taken() -> None:
    pairs = overlaps(["CS 1112"], frozenset({"CS 1110"}), CATALOG.forbidden_overlaps)
    assert pairs == [("CS 1110", "CS 1112")]
    pairs = overlaps(["CS 2110", "CS 2112"], frozenset(), CATALOG.forbidden_overlaps)
    assert pairs == [("CS 2110", "CS 2112")]
    assert overlaps(["CS 2800"], frozenset({"CS 1110"}), CATALOG.forbidden_overlaps) == []
