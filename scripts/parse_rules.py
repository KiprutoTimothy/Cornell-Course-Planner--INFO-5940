"""Parse prerequisite and corequisite text in the snapshot into stored rules (C10, C11, C24).

Run after `ingest_roster.py` and before `build_index.py`:

    uv run python scripts/parse_rules.py            # pattern parser only
    uv run python scripts/parse_rules.py --llm      # also two LLM parses for complex text

Simple text is parsed by U2's pattern parser and stored as verified (FR-5.2). With `--llm`,
other text goes to U4's Ingestion Parser (two independent parses) and U2's Parse Checks decide
whether it is verified (FR-5.3). Text that is not parsed, or fails a check, is stored as
unverified, so its verdict is always "Needs review" (BR-ING-3). Rules already stored for the
same course, kind and text are kept, so an interrupted `--llm` run resumes.
"""

import argparse
import asyncio
import time
from pathlib import Path

from course_planner.agent import AgentError, IngestionParser, LLMGateway, from_settings
from course_planner.catalog.snapshot import SnapshotStore
from course_planner.config import get_settings
from course_planner.prereq import RuleKind, StoredRule, check_llm_parse, pattern_stored_rule

SNAPSHOT = Path("data/snapshot")
SAVE_EVERY = 10


def unverified(course: str, kind: RuleKind, text: str) -> StoredRule:
    return StoredRule(
        course=course, kind=kind, original_text=text, rule=None, verified=False, method="llm"
    )


async def run(use_llm: bool, limit: int | None) -> None:
    snapshot = SnapshotStore(SNAPSHOT)
    courses = list(snapshot.iter_courses())
    known = {c.code for c in courses}
    subjects = frozenset(c.subject for c in courses)
    previous = {(r.course, r.kind, r.original_text): r for r in snapshot.load_rules()}
    parser = None
    if use_llm:
        config = from_settings(get_settings())
        if not config.llm_api_key:
            config = config.model_copy(update={"llm_api_key": "ollama"})
        parser = IngestionParser(LLMGateway(config))

    rules: list[StoredRule] = []
    counts = {"pattern": 0, "llm_verified": 0, "unverified": 0, "kept": 0}
    llm_calls = 0
    started = time.perf_counter()
    for course in courses:
        texts: list[tuple[RuleKind, str]] = [
            ("prerequisite", course.prerequisite_text),
            ("corequisite", course.corequisite_text),
        ]
        for kind, text in texts:
            if not text:
                continue
            old = previous.get((course.code, kind, text))
            if old is not None and (old.verified or not use_llm or old.rule is not None):
                rules.append(old)
                counts["kept"] += 1
                continue
            stored = pattern_stored_rule(course.code, kind, text)
            if stored is not None:
                counts["pattern"] += 1
            elif parser is not None and (limit is None or llm_calls < limit):
                llm_calls += 1
                try:
                    first, second = await parser.parse_twice(course.code, text)
                    check = check_llm_parse(text, first, second, subjects, known.__contains__)
                    stored = StoredRule(
                        course=course.code,
                        kind=kind,
                        original_text=text,
                        rule=first,
                        verified=check.verified,
                        method="llm",
                    )
                except AgentError:
                    stored = None  # BR-ING-3: stored as unverified
                counts["llm_verified" if stored and stored.verified else "unverified"] += 1
                stored = stored or unverified(course.code, kind, text)
                if llm_calls % SAVE_EVERY == 0:
                    snapshot.save_rules([*rules, stored])
                    elapsed = time.perf_counter() - started
                    print(f"  {llm_calls} LLM parses, {elapsed:.0f} s", flush=True)
            else:
                stored = unverified(course.code, kind, text)
                counts["unverified"] += 1
            rules.append(stored)
    snapshot.save_rules(rules)
    print(
        f"Stored {len(rules)} rules: {counts['pattern']} pattern, "
        f"{counts['llm_verified']} LLM verified, {counts['unverified']} unverified, "
        f"{counts['kept']} kept from the previous run"
    )


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--llm", action="store_true", help="parse complex text with the model")
    args.add_argument("--limit", type=int, default=None, help="at most this many LLM parses")
    ns = args.parse_args()
    asyncio.run(run(ns.llm, ns.limit))


if __name__ == "__main__":
    main()
