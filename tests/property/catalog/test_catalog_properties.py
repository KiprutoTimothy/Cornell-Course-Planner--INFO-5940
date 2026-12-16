import re

from hypothesis import given
from hypothesis import strategies as st

from course_planner.catalog.codes import normalize_course_code
from course_planner.catalog.search import rrf_merge


@given(
    subject=st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=2, max_size=5),
    number=st.integers(min_value=1000, max_value=9999),
)
def test_normalization_is_idempotent(subject: str, number: int) -> None:
    code = normalize_course_code(f"{subject}{number}")
    assert normalize_course_code(code) == code
    assert re.fullmatch(r"[A-Z]{2,5} \d{4}", code)


@given(
    rankings=st.lists(
        st.lists(
            st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ ", min_size=5, max_size=10),
            min_size=0,
            max_size=20,
        ),
        min_size=1,
        max_size=5,
    )
)
def test_rrf_merge_has_unique_output(rankings: list[list[str]]) -> None:
    result = rrf_merge(*rankings)
    assert len(result) == len(set(result))
