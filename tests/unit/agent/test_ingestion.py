"""C24 Ingestion Parser (BR-ING-1 to BR-ING-3)."""

import asyncio

import pytest

from course_planner.agent.errors import ModelOutputError
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.ingestion import IngestionParser
from course_planner.prereq import AllOf, AnyOf, CourseReq
from tests.unit.agent.fakes import (
    ScriptedChatModel,
    fast_config,
    json_reply,
    make_gateway,
    text_reply,
)

COURSE = {"kind": "course", "code": "CS 1110"}
ANY = {"kind": "any", "items": [COURSE, {"kind": "course", "code": "CS 1112"}]}


def test_ingestion_makes_two_parses_with_temperature_and_distinct_seeds() -> None:
    model = ScriptedChatModel(replies=[json_reply({"rule": COURSE}), json_reply({"rule": ANY})])
    asyncio.run(IngestionParser(make_gateway(model)).parse_twice("CS 2110", "CS 1110 or CS 1112"))
    assert len(model.calls) == 2
    assert [k["temperature"] for k in model.call_kwargs] == [0.7, 0.7]
    assert [k["seed"] for k in model.call_kwargs] == [1, 2]


def test_ingestion_requests_the_thinking_model() -> None:
    seen: list[bool] = []
    model = ScriptedChatModel(replies=[json_reply({"rule": COURSE})] * 2)

    def factory(thinking: bool) -> ScriptedChatModel:
        seen.append(thinking)
        return model

    asyncio.run(IngestionParser(LLMGateway(fast_config(), factory)).parse_twice("CS 2110", "t"))
    assert seen == [True]


def test_ingestion_returns_both_rules_unchanged() -> None:
    model = ScriptedChatModel(replies=[json_reply({"rule": COURSE}), json_reply({"rule": ANY})])
    first, second = asyncio.run(IngestionParser(make_gateway(model)).parse_twice("CS 2110", "t"))
    assert first == CourseReq(code="CS 1110")
    assert isinstance(second, AnyOf) and not isinstance(second, AllOf)


def test_ingestion_failure_is_returned_to_the_caller() -> None:
    model = ScriptedChatModel(replies=[text_reply("bad")] * 3)
    with pytest.raises(ModelOutputError):
        asyncio.run(IngestionParser(make_gateway(model)).parse_twice("CS 2110", "t"))
