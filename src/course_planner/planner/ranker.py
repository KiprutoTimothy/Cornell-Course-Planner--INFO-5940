"""C19 Recommendation Ranker: deterministic ranking (FR-4.3, FR-4.4).

Algorithm: business-logic-model.md section 5. Rules: BR-RNK-1 to BR-RNK-8, BR-OVL-2 and 3,
BR-ERR-4. Sort key: new skills (high first), not avoided before avoided, missing prerequisites
(low first), course code.
"""

import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from course_planner.planner.models import RankResult, Recommendation, StudentProfile
from course_planner.planner.ports import CatalogReader, ChainBuilder, SearchHit
from course_planner.planner.validator import overlap_partners, prereq_verdict
from course_planner.prereq import Verdict

logger = logging.getLogger(__name__)

DEFAULT_AVOID_THRESHOLD = 0.7
MAX_AVOID_TOPICS = 10
MAX_TOPIC_LENGTH = 100


def avoid_topics(text: str) -> list[str]:
    """Split `avoid_topics` on commas and semicolons: at most 10 topics of 100 characters."""
    topics = [part.strip()[:MAX_TOPIC_LENGTH] for part in re.split(r"[,;]", text)]
    return [t for t in topics if t][:MAX_AVOID_TOPICS]


@dataclass
class _Candidate:
    code: str
    covered: list[str]
    new: list[str]
    missing: int
    verdict: Verdict
    avoided: str | None


def rank_candidates(
    hits_by_skill: Mapping[str, Sequence[SearchHit]],
    profile: StudentProfile,
    catalog: CatalogReader,
    chain_builder: ChainBuilder,
    avoid_threshold: float = DEFAULT_AVOID_THRESHOLD,
) -> RankResult:
    """Rank the courses found for the student's mapped skills.

    Args:
        hits_by_skill: Search hits per mapped skill (keys are skill names, in display order).
        profile: The student's profile.
        catalog: Read-only catalog, including `similarity` for topics to avoid.
        chain_builder: Courses in a course's prerequisite chain that are not taken (U2).
        avoid_threshold: Cosine similarity at or above which a course matches an avoided
            topic (AVOID_SIMILARITY_THRESHOLD, default 0.7, F3:A).
    """
    taken = profile.taken()
    skills = list(hits_by_skill)
    hit_codes = {skill: {hit.code for hit in hits} for skill, hits in hits_by_skill.items()}
    already = {skill for skill in skills if hit_codes[skill] & taken}  # F2:A

    candidates = sorted(
        {
            code
            for codes in hit_codes.values()
            for code in codes
            if code not in taken
            and catalog.has_course(code)
            and not overlap_partners(code, taken, catalog)  # BR-OVL-2
        }
    )
    topics = avoid_topics(profile.avoid_topics)
    avoid_applied = True
    scored: list[_Candidate] = []
    for code in candidates:
        covered = [s for s in skills if code in hit_codes[s]]
        avoided: str | None = None
        if topics and avoid_applied:
            try:
                avoided = next(
                    (t for t in topics if catalog.similarity(t, code) >= avoid_threshold), None
                )
            except Exception as exc:  # BR-ERR-4: fail safe, rank without topics to avoid
                logger.warning("avoid_similarity_failed", extra={"error_type": type(exc).__name__})
                avoid_applied = False
                avoided = None
        scored.append(
            _Candidate(
                code=code,
                covered=covered,
                new=[s for s in covered if s not in already],
                missing=len(chain_builder(code, taken)),
                verdict=prereq_verdict(code, taken, profile, catalog),
                avoided=avoided,
            )
        )
    if not avoid_applied:
        for candidate in scored:
            candidate.avoided = None

    scored.sort(key=lambda c: (-len(c.new), c.avoided is not None, c.missing, c.code))

    placeable_codes: list[str] = []
    recommendations: list[Recommendation] = []
    for rank, candidate in enumerate(scored, start=1):
        blocker = next(
            (
                p
                for p in placeable_codes
                if overlap_partners(candidate.code, frozenset({p}), catalog)
            ),
            None,
        )
        if blocker is None:
            placeable_codes.append(candidate.code)
        info = catalog.get_course(candidate.code)
        assert info is not None  # candidates are filtered by has_course
        recommendations.append(
            Recommendation(
                code=candidate.code,
                title=info.title,
                credits_min=info.credits_min,
                credits_max=info.credits_max,
                roster_url=info.roster_url,
                skills_covered=tuple(candidate.covered),
                new_skills=tuple(candidate.new),
                missing_prereqs=candidate.missing,
                verdict=candidate.verdict,
                avoided_topic=candidate.avoided,
                placeable=blocker is None,
                overlaps_with=blocker,
                rank=rank,
            )
        )
    return RankResult(recommendations=tuple(recommendations), avoid_applied=avoid_applied)
