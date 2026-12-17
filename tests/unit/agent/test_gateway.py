"""C21 LLM Gateway: retries, breaker, structured output, logging (BR-GW-1 to BR-GW-6)."""

import asyncio
import logging

import pytest

from course_planner.agent.errors import ModelOutputError, ModelUnavailableError
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import GoalAssessment
from course_planner.agent.prompt_library import load_prompt
from course_planner.resilience import BreakerState
from tests.unit.agent.fakes import (
    ScriptedChatModel,
    fast_config,
    json_reply,
    make_gateway,
    text_reply,
)

SPECIFIC = {"status": "specific", "career": "data analyst"}
PROMPT = load_prompt("assess_goal")
DATA = {"goal": "become a data analyst", "answers": "(none)"}


def call(gateway, **kwargs):  # type: ignore[no-untyped-def]
    return asyncio.run(gateway.structured(PROMPT, DATA, GoalAssessment, **kwargs))


def test_gateway_structured_returns_validated_model_with_response_format() -> None:
    model = ScriptedChatModel(replies=[json_reply(SPECIFIC)])
    result = call(make_gateway(model))
    assert result == GoalAssessment(status="specific", career="data analyst")
    sent = model.call_kwargs[0]["response_format"]
    assert sent["type"] == "json_schema"
    assert sent["json_schema"]["name"] == "GoalAssessment"
    assert "status" in sent["json_schema"]["schema"]["properties"]


def test_gateway_invalid_json_three_times_raises_output_error_and_breaker_stays_closed() -> None:
    model = ScriptedChatModel(replies=[text_reply("not json")] * 3)
    gateway = make_gateway(model)
    with pytest.raises(ModelOutputError):
        call(gateway)
    assert len(model.calls) == 3
    assert gateway.breaker.state is BreakerState.CLOSED


def test_gateway_connection_error_three_times_raises_unavailable() -> None:
    model = ScriptedChatModel(replies=[ConnectionError("down")] * 3)
    gateway = make_gateway(model)
    with pytest.raises(ModelUnavailableError):
        call(gateway)
    assert len(model.calls) == 3


def test_gateway_breaker_opens_after_three_failed_calls_and_skips_the_model() -> None:
    model = ScriptedChatModel(replies=[ConnectionError("down")] * 9 + [json_reply(SPECIFIC)])
    gateway = make_gateway(model)
    for _ in range(3):
        with pytest.raises(ModelUnavailableError):
            call(gateway)
    assert gateway.breaker.state is BreakerState.OPEN
    with pytest.raises(ModelUnavailableError):
        call(gateway)
    assert len(model.calls) == 9
    assert len(model.replies) == 1


def test_gateway_success_after_one_invalid_reply_uses_two_attempts() -> None:
    model = ScriptedChatModel(replies=[text_reply("oops"), json_reply(SPECIFIC)])
    result = call(make_gateway(model))
    assert result.career == "data analyst"
    assert len(model.calls) == 2


def test_gateway_strips_think_prefix() -> None:
    reply = text_reply(
        '<think>\nlet me reason {"a": 1}\n</think>\n' + '{"status": "specific", '
        '"career": "data analyst"}'
    )
    result = call(make_gateway(ScriptedChatModel(replies=[reply])))
    assert result.status == "specific"


@pytest.mark.parametrize(
    ("replies", "expected"), [([text_reply("pong")], True), ([ConnectionError("x")] * 3, False)]
)
def test_gateway_ping_reports_reachability(replies: list, expected: bool) -> None:  # type: ignore[type-arg]
    gateway = make_gateway(ScriptedChatModel(replies=replies))
    assert asyncio.run(gateway.ping()) is expected


def test_gateway_ping_does_not_raise_when_breaker_is_open() -> None:
    gateway = make_gateway(ScriptedChatModel(replies=[ConnectionError("x")] * 9))
    for _ in range(3):
        assert asyncio.run(gateway.ping()) is False
    assert gateway.breaker.state is BreakerState.OPEN
    assert asyncio.run(gateway.ping()) is False


def test_gateway_ingestion_params_reach_the_model() -> None:
    model = ScriptedChatModel(replies=[json_reply(SPECIFIC)])
    call(make_gateway(model), thinking=True, temperature=0.7, seed=2)
    assert model.call_kwargs[0]["temperature"] == 0.7
    assert model.call_kwargs[0]["seed"] == 2


def test_gateway_thinking_flag_selects_the_model_from_the_factory() -> None:
    seen: list[bool] = []
    model = ScriptedChatModel(replies=[json_reply(SPECIFIC)])

    def factory(thinking: bool) -> ScriptedChatModel:
        seen.append(thinking)
        return model

    call(LLMGateway(fast_config(), model_factory=factory), thinking=True)
    assert seen == [True]


def test_gateway_logs_hold_no_prompt_or_student_text(caplog: pytest.LogCaptureFixture) -> None:
    secret = "my-secret-goal-text-xyz"
    model = ScriptedChatModel(replies=[text_reply("bad"), json_reply(SPECIFIC)])
    caplog.set_level(logging.DEBUG)
    asyncio.run(
        make_gateway(model).structured(PROMPT, {"goal": secret, "answers": "a"}, GoalAssessment)
    )
    assert caplog.records
    for record in caplog.records:
        assert secret not in record.getMessage()
        assert all(secret not in str(v) for v in record.__dict__.values())
    outcomes = [r.__dict__.get("outcome") for r in caplog.records]
    assert "ok" in outcomes
