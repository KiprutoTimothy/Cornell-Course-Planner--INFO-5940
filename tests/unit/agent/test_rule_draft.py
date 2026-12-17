"""RuleDraft accepts model output that leaves out unambiguous `kind` tags (Build and Test)."""

import pytest
from pydantic import ValidationError

from course_planner.agent.models import RuleDraft
from course_planner.prereq import AllOf, AnyOf, CourseReq, ReviewFlag


def test_rule_draft_tags_course_and_review_leaves_and_one_item_groups() -> None:
    raw = {
        "rule": {  # a one-item wrapper without a tag, as qwen3 returned it
            "items": [
                {
                    "kind": "any",
                    "items": [
                        {"code": "STSCI 2150"},
                        {"code": "STSCI 2200"},
                        {"reason": "or equivalent", "clause_id": "btry-3080-equivalent"},
                    ],
                }
            ]
        }
    }
    rule = RuleDraft.model_validate(raw).rule
    assert isinstance(rule, AllOf)
    group = rule.items[0]
    assert isinstance(group, AnyOf)
    assert isinstance(group.items[0], CourseReq)
    assert isinstance(group.items[2], ReviewFlag)


def test_rule_draft_rejects_an_untagged_group_of_several_items() -> None:
    raw = {"rule": {"items": [{"code": "CS 1110"}, {"code": "CS 1112"}]}}  # and? or?
    with pytest.raises(ValidationError):
        RuleDraft.model_validate(raw)
