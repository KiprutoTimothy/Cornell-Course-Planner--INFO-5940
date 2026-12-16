"""Property-based tests for C10 (P-C10-1 to P-C10-5, business-logic-model.md section 9)."""

from hypothesis import assume, given
from hypothesis import strategies as st

from course_planner.prereq import (
    Rule,
    codes_in_rule,
    codes_in_text,
    format_rule,
    logic_key,
    parse_pattern,
)
from tests.support.prereq_strategies import (
    FOREIGN_WORDS,
    PATTERN_CLAUSES,
    course_codes,
    pattern_rules,
)

atoms = st.one_of(
    course_codes,
    st.integers(min_value=1000, max_value=6999).map(str),
    st.sampled_from(PATTERN_CLAUSES),
)
joiners = st.sampled_from([" and ", " or ", ", ", "; ", "/", ", or ", ", and "])
soups = st.builds(
    lambda first, rest: first + "".join(j + a for j, a in rest),
    atoms,
    st.lists(st.tuples(joiners, atoms), max_size=8),
)


@given(rule=pattern_rules)
def test_p_c10_1_format_then_parse_round_trip(rule: Rule) -> None:
    parsed = parse_pattern(format_rule(rule))
    assert parsed is not None
    assert logic_key(parsed.rule) == logic_key(rule)
    assert parsed.assumptions == ()


@given(
    rule=pattern_rules,
    word=st.sampled_from(FOREIGN_WORDS),
    where=st.integers(min_value=0, max_value=200),
)
def test_p_c10_2_any_foreign_word_sends_text_to_the_llm(rule: Rule, word: str, where: int) -> None:
    parts = format_rule(rule).split(" ")
    parts.insert(where % (len(parts) + 1), word)
    assert parse_pattern(" ".join(parts)) is None


@given(text=soups)
def test_p_c10_3_parsed_codes_are_the_codes_in_the_text(text: str) -> None:
    parsed = parse_pattern(text)
    assume(parsed is not None)
    assert parsed is not None
    assert set(codes_in_rule(parsed.rule)) == set(codes_in_text(text))


@given(codes=st.lists(course_codes, min_size=3, max_size=3, unique=True))
def test_p_c10_4_mixed_and_or_notes_assumption_parentheses_do_not(codes: list[str]) -> None:
    a, b, c = codes
    for text in (f"{a} and {b} or {c}", f"{a} or {b} and {c}", f"{a}, {b} or {c}"):
        parsed = parse_pattern(text)
        assert parsed is not None
        assert parsed.assumptions
    for text in (f"({a} and {b}) or {c}", f"{a} or ({b} and {c})", f"{a}, {b}, or {c}"):
        parsed = parse_pattern(text)
        assert parsed is not None
        assert parsed.assumptions == ()


@given(text=st.text(max_size=300) | soups)
def test_p_c10_5_arbitrary_text_never_raises(text: str) -> None:
    parse_pattern(text)
