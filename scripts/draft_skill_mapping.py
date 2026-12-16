"""Draft reviewed skill mappings for team review (C23, B11:A, BR-SKL-9). Owner: Revanth (U4).

Usage:
    uv run python scripts/draft_skill_mapping.py "data analyst" "software engineer"
    uv run python scripts/draft_skill_mapping.py --collect

The first form writes one draft per career to data/reviewed_skills/drafts/. `--collect` adds
drafts to data/reviewed_skills/careers.json with `reviewed_by: "PENDING REVIEW"`, keeping any
entry a person has already reviewed. The app ignores entries still pending review: a reviewer
edits the skills if needed and sets `reviewed_by` and `reviewed_on` by hand.
"""

import argparse
import asyncio
import os
from pathlib import Path

from course_planner.agent.config import AgentConfig
from course_planner.agent.gateway import LLMGateway
from course_planner.agent.models import ReviewedMapping, ReviewedMappings, normalize_name
from course_planner.agent.skills import PENDING_REVIEW, SkillMapper, load_reviewed

ROOT = Path("data/reviewed_skills")
DRAFTS = ROOT / "drafts"
CAREERS = ROOT / "careers.json"


class _NoSearch:
    def query(self, text: str, top_k: int, min_level: int, max_level: int) -> list[object]:
        return []


async def draft(careers: list[str], config: AgentConfig) -> None:
    mapper = SkillMapper(LLMGateway(config), ReviewedMappings(careers=()), _NoSearch())  # type: ignore[arg-type]
    DRAFTS.mkdir(parents=True, exist_ok=True)
    for career in careers:
        mapping = await mapper.draft_reviewed_mapping(career)
        path = DRAFTS / f"{normalize_name(career).replace(' ', '_')}.json"
        path.write_text(mapping.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path}")


def collect() -> None:
    current = load_reviewed(CAREERS).careers
    by_name = {normalize_name(entry.career): entry for entry in current}
    for path in sorted(DRAFTS.glob("*.json")):
        entry = ReviewedMapping.model_validate_json(path.read_text(encoding="utf-8"))
        key = normalize_name(entry.career)
        if key not in by_name or by_name[key].reviewed_by == PENDING_REVIEW:
            by_name[key] = entry
    out = ReviewedMappings(careers=tuple(sorted(by_name.values(), key=lambda e: e.career)))
    CAREERS.write_text(out.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"wrote {CAREERS} ({len(out.careers)} careers)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("careers", nargs="*", help="careers to draft")
    parser.add_argument("--collect", action="store_true", help="merge drafts into careers.json")
    args = parser.parse_args()
    if args.collect:
        collect()
        return
    base_url = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    asyncio.run(draft(args.careers, AgentConfig(llm_base_url=base_url)))


if __name__ == "__main__":
    main()
