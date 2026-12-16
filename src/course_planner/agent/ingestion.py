"""C24 Ingestion Parser: two independent LLM parses of complex prerequisite text (BR-ING).

Used only by U1's offline ingestion script. Both parses go to U2's Parse Checks unchanged;
U4 never decides whether a rule is verified (BR-ING-2).
"""

from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import RuleDraft
from course_planner.agent.prompt_library import load_prompt
from course_planner.prereq import Rule

TEMPERATURE = 0.7
SEEDS = (1, 2)
MAX_TEXT = 2000


class IngestionParser:
    def __init__(self, gateway: LLMGateway) -> None:
        self._gateway = gateway

    async def parse_twice(self, course: str, text: str) -> tuple[Rule, Rule]:
        """Two calls, thinking on, temperature 0.7, seeds 1 and 2 (BR-ING-1).

        Raises:
            ModelUnavailableError, ModelOutputError: The caller stores the text as unverified
                (BR-ING-3).
        """
        prompt = load_prompt("parse_prerequisite")
        data = {"course": course, "text": text[:MAX_TEXT]}
        thinking = self._gateway.config.llm_thinking_ingestion
        drafts = [
            await self._gateway.structured(
                prompt, data, RuleDraft, thinking=thinking, temperature=TEMPERATURE, seed=seed
            )
            for seed in SEEDS
        ]
        return drafts[0].rule, drafts[1].rule
