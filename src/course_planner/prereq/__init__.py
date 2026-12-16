"""U2 Prerequisite Engine. Owner: Carey.

C9 Rule Model, C10 Pattern Parser, C11 Parse Checks, C12 Prerequisite Evaluator, C13 Chain
Builder, C14 Checklist Builder (CR-1). Pure and deterministic: no I/O, no LLM (NFR-7.1).
"""

from course_planner.prereq.chain import (
    ChainClause,
    ChainCourse,
    ChainGroup,
    ChainNode,
    ChainNote,
    PrereqChain,
    build_chain,
)
from course_planner.prereq.checklist import Checklist, ChecklistItem, build_checklist
from course_planner.prereq.checks import CHECK_NAMES, ParseCheckResult, check_llm_parse
from course_planner.prereq.codes import (
    CLAUSE_ID_PATTERN,
    COURSE_CODE_PATTERN,
    codes_in_text,
    is_clause_id,
    is_course_code,
)
from course_planner.prereq.evaluator import (
    AllOf,
    AnyOf,
    CourseReq,
    ReviewFlag,
    Rule,
    Status,
    Verdict,
    evaluate,
)
from course_planner.prereq.parser import (
    PatternParse,
    parse_pattern,
    parse_simple,
    pattern_stored_rule,
)
from course_planner.prereq.rules import (
    RuleKind,
    StoredRule,
    assign_clause_ids,
    canonical,
    clauses_in_rule,
    codes_in_rule,
    evaluate_stored,
    format_rule,
    logic_key,
    simplify,
)

__all__ = [
    "CHECK_NAMES",
    "CLAUSE_ID_PATTERN",
    "COURSE_CODE_PATTERN",
    "AllOf",
    "AnyOf",
    "ChainClause",
    "ChainCourse",
    "ChainGroup",
    "ChainNode",
    "ChainNote",
    "Checklist",
    "ChecklistItem",
    "CourseReq",
    "ParseCheckResult",
    "PatternParse",
    "PrereqChain",
    "ReviewFlag",
    "Rule",
    "RuleKind",
    "Status",
    "StoredRule",
    "Verdict",
    "assign_clause_ids",
    "build_chain",
    "build_checklist",
    "canonical",
    "check_llm_parse",
    "clauses_in_rule",
    "codes_in_rule",
    "codes_in_text",
    "evaluate",
    "evaluate_stored",
    "format_rule",
    "is_clause_id",
    "is_course_code",
    "logic_key",
    "parse_pattern",
    "parse_simple",
    "pattern_stored_rule",
    "simplify",
]
