"""C19 Recommendation Ranker: example-based tests (US-4.1, US-1.3, F2:A, F3:A, Q11:A)."""

from dataclasses import dataclass

from course_planner.planner import rank_candidates
from course_planner.planner.models import StudentProfile
from course_planner.planner.ranker import avoid_topics
from course_planner.prereq import Status
from tests.support.fixture_catalog import FixtureCatalog, reference_chain, standard_catalog
from tests.support.strategies import make_profile


@dataclass(frozen=True)
class Hit:
    code: str


def hits(mapping: dict[str, list[str]]) -> dict[str, list[Hit]]:
    return {skill: [Hit(c) for c in codes] for skill, codes in mapping.items()}


def rank(
    mapping: dict[str, list[str]], profile: StudentProfile, catalog: FixtureCatalog | None = None
):  # type: ignore[no-untyped-def]
    cat = catalog or standard_catalog()
    return rank_candidates(hits(mapping), profile, cat, reference_chain(cat))


def codes(result) -> list[str]:  # type: ignore[no-untyped-def]
    return [r.code for r in result.recommendations]


def test_ranker_every_entry_names_a_covered_skill() -> None:  # US-4.1
    result = rank(
        {"python": ["CS 1110", "INFO 2950"], "statistics": ["STSCI 2150"]}, make_profile()
    )
    assert all(r.skills_covered for r in result.recommendations)
    assert [r.rank for r in result.recommendations] == [1, 2, 3]


def test_ranker_more_new_skills_rank_higher() -> None:
    result = rank({"python": ["CS 1110", "INFO 2950"], "statistics": ["INFO 2950"]}, make_profile())
    assert codes(result)[0] == "INFO 2950"


def test_ranker_same_skills_fewer_missing_prereqs_rank_higher() -> None:  # US-4.1
    result = rank({"programming": ["CS 3110", "CS 2110"]}, make_profile(completed=["CS 1110"]))
    assert codes(result) == ["CS 2110", "CS 3110"]
    assert result.recommendations[1].missing_prereqs == 2  # CS 2110 and CS 2800


def test_ranker_excludes_taken_and_their_overlaps() -> None:  # US-4.1, FR-4.4
    result = rank(
        {"programming": ["CS 2110", "CS 2112", "CS 3110"]},
        make_profile(completed=["CS 1110", "CS 2110"]),
    )
    assert "CS 2110" not in codes(result)
    assert "CS 2112" not in codes(result)


def test_ranker_skills_already_covered_by_taken_courses_count_less() -> None:  # F2:A
    result = rank(
        {"python": ["CS 1110", "INFO 2950"], "statistics": ["ORIE 3500"]},
        make_profile(completed=["CS 1110"]),
    )
    by_code = {r.code: r for r in result.recommendations}
    assert by_code["INFO 2950"].new_skills == ()
    assert by_code["ORIE 3500"].new_skills == ("statistics",)
    assert codes(result)[0] == "ORIE 3500"


def test_ranker_avoided_topic_ranks_lower() -> None:  # US-1.3
    mapping = {"logic": ["ECE 2300", "CS 2800"]}
    plain = rank(mapping, make_profile(completed=["CS 1110"]))
    assert codes(plain) == ["CS 2800", "ECE 2300"]  # tie: course code
    avoided = rank({"logic": ["ECE 2300", "INFO 1998"]}, make_profile(avoid_topics="hardware"))
    assert codes(avoided) == ["INFO 1998", "ECE 2300"]
    assert avoided.recommendations[1].avoided_topic == "hardware"


def test_ranker_avoided_course_still_above_fewer_new_skills() -> None:  # Q5:A key order
    result = rank(
        {"logic": ["ECE 2300"], "circuits": ["ECE 2300"], "seminar": ["INFO 1998"]},
        make_profile(avoid_topics="hardware"),
    )
    assert codes(result) == ["ECE 2300", "INFO 1998"]


def test_ranker_similarity_failure_fails_safe() -> None:  # BR-ERR-4
    cat = standard_catalog()
    cat.similarity_fails = True
    result = rank({"logic": ["ECE 2300", "INFO 1998"]}, make_profile(avoid_topics="hardware"), cat)
    assert result.avoid_applied is False
    assert all(r.avoided_topic is None for r in result.recommendations)


def test_ranker_lower_ranked_overlap_is_not_placeable() -> None:  # Q11:A
    result = rank({"programming": ["CS 2110", "CS 2112"]}, make_profile(completed=["CS 1110"]))
    by_code = {r.code: r for r in result.recommendations}
    assert by_code["CS 2110"].placeable
    assert not by_code["CS 2112"].placeable
    assert by_code["CS 2112"].overlaps_with == "CS 2110"


def test_ranker_attaches_verdicts() -> None:
    result = rank({"programming": ["CS 3110"]}, make_profile())
    assert result.recommendations[0].verdict.status is Status.NOT_MET


def test_ranker_ignores_codes_not_in_catalog() -> None:
    assert codes(rank({"x": ["ZZZ 9999", "CS 1110"]}, make_profile())) == ["CS 1110"]


def test_avoid_topics_split_and_limits() -> None:
    assert avoid_topics(" hardware ; circuits,, ") == ["hardware", "circuits"]
    assert len(avoid_topics(",".join(f"t{i}" for i in range(15)))) == 10
    assert len(avoid_topics("x" * 150)[0]) == 100
