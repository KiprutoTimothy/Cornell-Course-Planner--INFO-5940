"""C21 LLM Gateway with the LC-5 guard and LC-6 warm-up: the only place U4 calls a model.

Every call: breaker check (RP-2), global concurrency slot (SP-3), 60 s per attempt, 3 attempts
with backoff (RP-1); structured output is validated with Pydantic and invalid output is a
failed attempt. Logs hold event, model, duration, attempts, and outcome only (NFR-4.2).
"""

import logging
import re
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr, ValidationError

from course_planner.agent.config import AgentConfig
from course_planner.agent.errors import ModelOutputError, ModelUnavailableError
from course_planner.agent.prompt_library import Prompt
from course_planner.resilience import CircuitBreaker, ConcurrencyLimit, run_with_retry

log = logging.getLogger(__name__)

ModelFactory = Callable[[bool], BaseChatModel]
"""(thinking on?) -> chat model. Tests pass a factory that returns a fake chat model."""

_THINK = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)


class LLMGateway:
    """Guarded access to the configured OpenAI-compatible model (Ollama by default)."""

    def __init__(
        self,
        config: AgentConfig,
        model_factory: ModelFactory | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self._factory = model_factory or self._openai_model
        self._models: dict[bool, BaseChatModel] = {}
        self.breaker = CircuitBreaker(
            config.breaker_failure_threshold, config.breaker_reset_seconds, clock
        )
        self._limit = ConcurrencyLimit(config.llm_max_concurrency)
        self.warm = False

    def _openai_model(self, thinking: bool) -> BaseChatModel:
        cfg = self.config
        extra: dict[str, Any] = {} if thinking else {"reasoning_effort": "none"}  # spike-verified
        return ChatOpenAI(
            model=cfg.active_model,
            base_url=cfg.llm_base_url,
            api_key=SecretStr(cfg.llm_api_key),
            timeout=cfg.llm_timeout_seconds,
            max_retries=0,  # retries are ours (RP-1), so attempts are counted once
            extra_body={"keep_alive": cfg.ollama_keep_alive},
            **extra,
        )

    def model(self, thinking: bool = False) -> BaseChatModel:
        if thinking not in self._models:
            self._models[thinking] = self._factory(thinking)
        return self._models[thinking]

    def chat_model(self) -> BaseChatModel:
        """The tool-calling model for the revision agent node (thinking off)."""
        return self.model(self.config.llm_thinking_interactive)

    async def _guarded[T](self, event: str, fn: Callable[[], Awaitable[T]]) -> T:
        if not self.breaker.allow():
            log.warning("llm_call", extra={"event": event, "outcome": "circuit_open"})
            raise ModelUnavailableError()
        attempts = 0

        async def attempt() -> T:
            nonlocal attempts
            attempts += 1
            async with self._limit.slot():
                return await fn()

        start = time.perf_counter()
        try:
            result = await run_with_retry(
                attempt,
                attempts=self.config.llm_attempts,
                backoff_seconds=self.config.llm_backoff_seconds,
                timeout_seconds=self.config.llm_timeout_seconds,
            )
        except ValidationError as exc:
            # The model answered, so the runtime is reachable: not a breaker failure.
            self.breaker.record_success()
            self._log(event, start, attempts, "invalid_output")
            raise ModelOutputError() from exc
        except Exception as exc:
            self.breaker.record_failure()
            self._log(event, start, attempts, "unavailable")
            raise ModelUnavailableError() from exc
        self.breaker.record_success()
        self._log(event, start, attempts, "ok")
        return result

    def _log(self, event: str, start: float, attempts: int, outcome: str) -> None:
        log.info(
            "llm_call",
            extra={
                "event": event,
                "model": self.config.active_model,
                "duration_ms": round((time.perf_counter() - start) * 1000),
                "attempts": attempts,
                "outcome": outcome,
            },
        )

    async def structured[T: BaseModel](
        self,
        prompt: Prompt,
        data: Mapping[str, str],
        schema: type[T],
        thinking: bool = False,
        **params: Any,
    ) -> T:
        """One structured-output call, validated against `schema`.

        Args:
            prompt: Loaded prompt; slot values in `data` are wrapped as DATA blocks.
            data: Untrusted slot values.
            schema: Pydantic model the answer must match.
            thinking: Thinking mode (on only for offline ingestion).
            **params: Extra request fields, for example `temperature` and `seed`.

        Raises:
            ModelUnavailableError: Breaker open or the model did not answer.
            ModelOutputError: Every attempt returned invalid output.
        """
        system, user = prompt.render(data)
        messages = [SystemMessage(system), HumanMessage(user)]
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
        }
        model = self.model(thinking)

        async def call() -> T:
            reply = await model.ainvoke(messages, response_format=response_format, **params)
            text = reply.content if isinstance(reply.content, str) else ""
            return schema.model_validate_json(_THINK.sub("", text))

        return await self._guarded(f"structured:{prompt.name}", call)

    async def invoke_chat(
        self,
        runnable: Runnable[Sequence[BaseMessage], BaseMessage],
        messages: Sequence[BaseMessage],
    ) -> BaseMessage:
        """Guarded call of the tool-bound chat model (revision agent node)."""

        async def call() -> BaseMessage:
            return await runnable.ainvoke(messages)

        return await self._guarded("agent", call)

    async def ping(self) -> bool:
        """Deep health: one one-token request. Never raises."""
        try:
            await self._guarded(
                "ping",
                lambda: self.model(False).ainvoke([HumanMessage("ping")], max_tokens=1),
            )
        except ModelUnavailableError:
            return False
        return True

    async def warm_up(self) -> bool:
        """LC-6: load the model at startup; health reports "warming up" until this finishes."""
        self.warm = await self.ping()
        return self.warm
