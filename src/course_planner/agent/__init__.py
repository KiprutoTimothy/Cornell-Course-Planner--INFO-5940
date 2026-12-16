"""U4 Agent and Services: all LLM work and the service layer (C21 to C27). Owner: Revanth.

Public API per unit-of-work.md (U4 "Provides"). Services live in `agent.services`.
"""

from course_planner.agent.config import AgentConfig, from_settings
from course_planner.agent.errors import (
    AgentError,
    ModelOutputError,
    ModelUnavailableError,
    ServiceInputError,
    StateError,
)
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.graph import GraphDeps, build_planning_graph, build_revision_graph
from course_planner.agent.ingestion import IngestionParser
from course_planner.agent.prompt_library import Prompt, load_prompt
from course_planner.agent.skills import SkillMapper, load_reviewed
from course_planner.agent.tools import ToolContext, make_tools
from course_planner.agent.wiring import chain_builder_from

__all__ = [
    "AgentConfig",
    "AgentError",
    "GraphDeps",
    "IngestionParser",
    "LLMGateway",
    "ModelOutputError",
    "ModelUnavailableError",
    "Prompt",
    "ServiceInputError",
    "SkillMapper",
    "StateError",
    "ToolContext",
    "build_planning_graph",
    "build_revision_graph",
    "chain_builder_from",
    "from_settings",
    "load_prompt",
    "load_reviewed",
    "make_tools",
]
