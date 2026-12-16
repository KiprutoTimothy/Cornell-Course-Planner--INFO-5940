"""U4 settings port (code generation plan Question 1:A).

`config.py` (C1 `Settings`) belongs to U1. U4 reads only the values below, so it holds them in
its own frozen model and builds it from U1's `Settings` with `from_settings` once that exists.
Defaults follow docs/technical-environment.md (Configuration, Example 5) and the shared NFR
Design settings table.
"""

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_REVIEWED_SKILLS = Path("data/reviewed_skills/careers.json")


class AgentConfig(BaseModel):
    """LLM, resilience, and planning values U4 reads."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    llm_base_url: str = "http://host.docker.internal:11434/v1"
    llm_model: str = "qwen3:8b"
    llm_fallback_model: str = "qwen3:4b"
    llm_use_fallback: bool = False
    llm_api_key: str = "ollama"
    llm_thinking_interactive: bool = False
    llm_thinking_ingestion: bool = True
    llm_timeout_seconds: Annotated[float, Field(gt=0)] = 60.0
    llm_attempts: Annotated[int, Field(ge=1, le=5)] = 3
    llm_backoff_seconds: Annotated[float, Field(ge=0)] = 1.0
    llm_max_concurrency: Annotated[int, Field(ge=1, le=4)] = 2
    breaker_failure_threshold: Annotated[int, Field(ge=1, le=10)] = 3
    breaker_reset_seconds: Annotated[float, Field(ge=5, le=300)] = 30.0
    ollama_keep_alive: str = "30m"
    placement_retries: Annotated[int, Field(ge=0, le=3)] = 2
    avoid_similarity_threshold: Annotated[float, Field(ge=0.0, le=1.0)] = 0.7
    reviewed_skills_path: Path = DEFAULT_REVIEWED_SKILLS

    @property
    def active_model(self) -> str:
        return self.llm_fallback_model if self.llm_use_fallback else self.llm_model


def from_settings(settings: object) -> AgentConfig:
    """Build the config from U1's `Settings`, taking every field it defines by the same name."""
    values = {
        name: getattr(settings, name)
        for name in AgentConfig.model_fields
        if hasattr(settings, name)
    }
    return AgentConfig(**values)
