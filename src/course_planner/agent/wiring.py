"""Adapters between U4's ports and U3's expectations (C26, refinement R4)."""

from course_planner.agent.ports import CatalogReader, ChainPort
from course_planner.planner import ChainBuilder


def chain_builder_from(build_chain: ChainPort, catalog: CatalogReader) -> ChainBuilder:
    """U3's `ChainBuilder` (target, taken) -> missing codes, from U2's `build_chain`."""

    def chain(target: str, taken: frozenset[str]) -> frozenset[str]:
        return build_chain(
            target, taken, lambda code: catalog.get_rule(code, "prerequisite")
        ).missing_courses

    return chain
