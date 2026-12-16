"""C10 Pattern Parser: deterministic parsing of simple prerequisite text (FR-5.2, FR-5.6).

Owner: U2 Prerequisite Engine (Carey). Rules BR-PAT-1 to BR-PAT-10, BR-COD, BR-CLA;
algorithm in business-logic-model.md section 2. Text the grammar does not fully cover
returns None and goes to the LLM Ingestion Parser (U4) and the Parse Checks (C11).
"""

import re
from dataclasses import dataclass, field
from typing import Literal, cast

from pydantic import BaseModel

from course_planner.prereq.codes import MAX_RULE_TEXT, clause_slug
from course_planner.prereq.evaluator import AllOf, AnyOf, CourseReq, ReviewFlag, Rule
from course_planner.prereq.rules import (
    RuleKind,
    StoredRule,
    assign_clause_ids,
    format_rule,
    simplify,
)

MAX_NESTING = 8

ASSUMPTION_NOTE = (
    'Default reading used: commas and semicolons separate required groups, and "and" binds '
    'tighter than "or" (FR-5.6). Read as: {reading}'
)

_LABEL = re.compile(
    r"\s*(?:pre-?requisites?(?:\s+or\s+co-?requisites?)?|co-?requisites?)\s*:\s*", re.IGNORECASE
)
_LABEL_WORD = re.compile(r"pre-?requisite|co-?requisite", re.IGNORECASE)

# One alternative per token type; no nested repetition, so scanning is linear (BR-ERR-4).
_TOKEN = re.compile(
    r"(?P<ws>\s+)"
    r"|(?P<code>[A-Z]{2,5} ?\d{4})(?![0-9A-Za-z])"
    r"|(?P<bare>\d{4})(?![0-9A-Za-z])"
    r"|(?P<poi>(?i:(?:permission|consent)\s+of\s+(?:the\s+)?instructor|instructor(?:'s)?\s+permission))(?![A-Za-z])"
    r"|(?P<equiv>(?i:(?:(?:its|an|the)\s+)?equivalent))(?![A-Za-z])"
    r"|(?P<and>(?i:and))(?![A-Za-z])"
    r"|(?P<or>(?i:or))(?![A-Za-z])"
    r"|(?P<comma>[,;])"
    r"|(?P<slash>/)"
    r"|(?P<lp>\()"
    r"|(?P<rp>\))"
)

TokenKind = Literal["code", "poi", "equiv", "and", "or", "comma", "slash", "lp", "rp"]


class PatternParse(BaseModel):
    """A successful deterministic parse."""

    rule: Rule
    assumptions: tuple[str, ...] = ()


class _Reject(Exception):
    """The text is not a known pattern."""


@dataclass(frozen=True)
class _Token:
    kind: TokenKind
    text: str


def _strip(text: str) -> str:
    """Remove one leading label and one final period (BR-PAT-1, BR-PAT-2)."""
    label = _LABEL.match(text)
    if label:
        text = text[label.end() :]
    if _LABEL_WORD.search(text):
        raise _Reject
    text = text.strip()
    if text.endswith("."):
        text = text[:-1]
    if "." in text:
        raise _Reject
    return text


def _tokens(text: str) -> list[_Token]:
    """Scan into tokens (BR-PAT-3); a bare number takes the previous subject (BR-COD-2)."""
    tokens: list[_Token] = []
    subject: str | None = None
    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if match is None:
            raise _Reject
        pos = match.end()
        kind = match.lastgroup
        if kind == "ws":
            continue
        if kind == "code":
            letters = match["code"].rstrip("0123456789").strip()
            subject = letters
            tokens.append(_Token("code", f"{letters} {match['code'][-4:]}"))
        elif kind == "bare":
            joined = bool(tokens) and tokens[-1].kind in ("and", "or", "comma", "slash")
            if subject is None or not joined:
                raise _Reject
            tokens.append(_Token("code", f"{subject} {match['bare']}"))
        else:
            tokens.append(_Token(cast(TokenKind, kind), " ".join(match.group().split())))
    if not tokens:
        raise _Reject
    return tokens


@dataclass
class _Parser:
    tokens: list[_Token]
    pos: int = 0
    assumption: bool = False
    depth: int = 0
    _joiners: list[set[str]] = field(default_factory=list)

    def peek(self) -> TokenKind | None:
        return self.tokens[self.pos].kind if self.pos < len(self.tokens) else None

    def take(self) -> _Token:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self) -> Rule:
        rule = self.list_()
        if self.pos != len(self.tokens):
            raise _Reject
        return rule

    def list_(self) -> Rule:
        """Comma and semicolon groups at one parenthesis level (BR-PAT-5, BR-PAT-6)."""
        self._joiners.append(set())
        segments: list[tuple[str | None, Rule, bool]] = []
        while True:
            lead: str | None = None
            if self.peek() in ("and", "or"):
                lead = self.take().kind
            rule, single = self.or_()
            segments.append((lead, rule, single))
            if self.peek() != "comma":
                break
            self.take()
        joiners = self._joiners.pop()
        if segments[0][0] is not None:
            raise _Reject
        last_lead, _, last_single = segments[-1]
        serial = (
            len(segments) >= 2
            and last_lead is not None
            and last_single
            and all(lead is None and single for lead, _, single in segments[:-1])
        )
        if serial:
            assert last_lead is not None
            joiners.add(last_lead)
            items = [rule for _, rule, _ in segments]
            combined: Rule = AllOf(items=items) if last_lead == "and" else AnyOf(items=items)
        else:
            combined = segments[0][1]
            for lead, rule, _ in segments[1:]:
                word = lead or "and"  # a plain comma joins with AND (FR-5.6)
                joiners.add(word)
                combined = (
                    AllOf(items=[combined, rule])
                    if word == "and"
                    else AnyOf(items=[combined, rule])
                )
        if {"and", "or"} <= joiners:  # BR-PAT-7
            self.assumption = True
        return combined

    def or_(self) -> tuple[Rule, bool]:
        first, single = self.and_()
        items = [first]
        while self.peek() == "or":
            self.take()
            items.append(self.and_()[0])
            self._joiners[-1].add("or")
        return (first, single) if len(items) == 1 else (AnyOf(items=items), False)

    def and_(self) -> tuple[Rule, bool]:
        first, single = self.slash()
        items = [first]
        while self.peek() == "and":
            self.take()
            items.append(self.slash()[0])
            self._joiners[-1].add("and")
        return (first, single) if len(items) == 1 else (AllOf(items=items), False)

    def slash(self) -> tuple[Rule, bool]:
        """Cross-listed codes ("CS 2110/ENGRD 2110") bind tightest and never add a joiner."""
        first, single = self.atom()
        items = [first]
        while self.peek() == "slash":
            self.take()
            items.append(self.atom()[0])
        return (first, single) if len(items) == 1 else (AnyOf(items=items), False)

    def atom(self) -> tuple[Rule, bool]:
        kind = self.peek()
        if kind == "code":
            return CourseReq(code=self.take().text), True
        if kind == "poi":
            text = self.take().text
            return ReviewFlag(reason=text, clause_id=clause_slug(text)), True
        if kind == "equiv":
            after_or = self.pos > 0 and self.tokens[self.pos - 1].kind == "or"
            text = self.take().text
            reason = f"or {text}" if after_or else text  # BR-CLA-1
            return ReviewFlag(reason=reason, clause_id=clause_slug(reason)), True
        if kind == "lp":
            self.take()
            self.depth += 1
            if self.depth > MAX_NESTING:
                raise _Reject
            rule = self.list_()
            if self.peek() != "rp":
                raise _Reject
            self.take()
            self.depth -= 1
            return rule, False
        raise _Reject


def parse_pattern(text: str) -> PatternParse | None:
    """Parse simple prerequisite text deterministically, or return None (send to the LLM).

    Returns the simplified rule with clause IDs assigned, and the FR-5.6 note when the
    default "and/or" reading was needed (BR-PAT-7, BR-PAT-8).
    """
    if not text.strip() or len(text) > MAX_RULE_TEXT:  # BR-PAT-10
        return None
    try:
        parser = _Parser(_tokens(_strip(text)))
        rule = assign_clause_ids(simplify(parser.parse()))
    except _Reject:
        return None
    notes = (ASSUMPTION_NOTE.format(reading=format_rule(rule)),) if parser.assumption else ()
    return PatternParse(rule=rule, assumptions=notes)


def parse_simple(text: str) -> Rule | None:
    """Contract form of `parse_pattern` (component-methods.md C10): the rule only."""
    parsed = parse_pattern(text)
    return parsed.rule if parsed else None


def pattern_stored_rule(course: str, kind: RuleKind, text: str) -> StoredRule | None:
    """The snapshot record for pattern-parsed text, or None when the LLM must parse it."""
    parsed = parse_pattern(text)
    if parsed is None:
        return None
    return StoredRule(
        course=course,
        kind=kind,
        original_text=text,
        rule=parsed.rule,
        verified=True,
        method="pattern",
        assumptions=parsed.assumptions,
    )
