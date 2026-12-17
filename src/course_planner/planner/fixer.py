"""C18 Plan Fixer: repair violations by moving courses, or report a conflict (FR-6.3, FR-6.6).

Algorithm: business-logic-model.md section 4. Rules: BR-FIX-1 to BR-FIX-8, BR-PIN-3, BR-PIN-4.
The Fixer never drops a course the student or planner chose (Q1:A); it only removes duplicate,
already-taken, and unknown codes (BR-FIX-2). Its output always passes the validator, or it
returns a conflict (BR-FIX-4).
"""

from collections.abc import Callable, Sequence

from course_planner.planner.models import (
    FixResult,
    Plan,
    PlanChangeNote,
    PlanConflict,
    PlannedCourse,
    RelaxOption,
    StudentProfile,
    Violation,
    ViolationKind,
    term_key,
    term_type,
)
from course_planner.planner.ports import CatalogReader
from course_planner.planner.terms import (
    extension_term,
    offering_status,
    placeable_terms,
    plan_terms,
    term_credits,
)
from course_planner.planner.validator import (
    coreq_verdict,
    overlap_partners,
    prereq_verdict,
    rule_codes,
    validate_plan,
)
from course_planner.prereq import Status

K = ViolationKind
_Slots = dict[str, list[PlannedCourse]]


def fix_plan(
    plan: Plan,
    violations: Sequence[Violation],
    profile: StudentProfile,
    catalog: CatalogReader,
    protected: frozenset[str] = frozenset(),
    rank_order: Sequence[str] = (),
) -> FixResult:
    """Repair `plan` by moving courses, or return a conflict.

    Args:
        plan: The plan to repair.
        violations: The validator's output for `plan`. Empty means the plan is returned as is.
        profile: The student's profile (pins, blocked terms, credit range, taken courses).
        catalog: Read-only catalog.
        protected: Courses the student just edited; treated as fixed for this repair (Q10:A).
        rank_order: Ranked course codes, used only to break ties deterministically (BR-FIX-7).
    """
    if not violations:  # BR-FIX-6
        return FixResult(plan=plan)

    horizon = plan_terms(profile.graduation_term)
    placeable = placeable_terms(profile)
    notes: list[PlanChangeNote] = []
    entries = _clean_up(plan, profile, catalog, notes)

    if not placeable:  # BR-HOR-3
        remaining = validate_plan(plan, profile, catalog)
        return FixResult(
            plan=None,
            changes=tuple(notes),
            conflict=_conflict(remaining, [c.code for c, _ in entries], profile, protected),
        )

    slots: _Slots = {term: [] for term in horizon}
    unplaced: list[str] = []
    immovable = set(profile.fixed) | set(protected)

    # Immovable courses stay where they are; pinned ones go to their pinned term (BR-PIN-2, 3).
    present = {course.code for course, _ in entries}
    for code, pinned in sorted(profile.fixed.items()):
        if code not in present and code not in profile.taken():
            info = catalog.get_course(code)
            if info is None:
                unplaced.append(code)
                continue
            entries.append(
                (
                    PlannedCourse(
                        code=code,
                        credits=info.credits_min,
                        credits_min=info.credits_min,
                        credits_max=info.credits_max,
                        fixed=True,
                    ),
                    pinned,
                )
            )
            notes.append(
                PlanChangeNote(
                    code=code,
                    action="placed_fixed",
                    to_term=pinned,
                    reason="pinned course was missing from the plan",
                )
            )
    movable: list[tuple[PlannedCourse, str]] = []
    for course, term in entries:
        course = _fit_credits(course, catalog, notes)
        if course.code in immovable:
            target = profile.fixed.get(course.code, term)
            if target in slots:
                slots[target].append(course)
                if target != term:
                    notes.append(
                        PlanChangeNote(
                            code=course.code,
                            action="moved",
                            from_term=term,
                            to_term=target,
                            reason="pinned term",
                        )
                    )
            else:
                unplaced.append(course.code)
        else:
            movable.append((course, term))

    rank_index = {code: i for i, code in enumerate(rank_order)}
    ordered = _dependency_order(movable, horizon, rank_index, catalog)
    narrow_first = _dependency_order(
        movable, horizon, rank_index, catalog, flexibility=_flexibility(placeable, catalog)
    )
    feeders = _feeders(ordered, slots, catalog)
    first: tuple[list[Violation], list[str], list[PlanChangeNote]] | None = None
    # Attempt 1 keeps courses near their current term (BR-FIX-5). Attempt 2 runs only if
    # attempt 1 fails: courses other courses need go as early as possible. Attempt 3 runs
    # only if both fail: courses offered in one kind of term (fall or spring) are placed
    # before courses offered in both, so flexible courses do not take the only terms the
    # others can use (Build and Test, live run 2026-12-17).
    for order, early in ((ordered, frozenset[str]()), (ordered, feeders), (narrow_first, feeders)):
        trial = {term: list(courses) for term, courses in slots.items()}
        trial_unplaced = list(unplaced)
        trial_notes = list(notes)
        for course, origin in order:
            fit = _first_fit(
                course,
                origin,
                trial,
                horizon,
                placeable,
                immovable,
                profile,
                catalog,
                earliest=course.code in early,
            )
            if fit is None:
                trial_unplaced.append(course.code)
                continue
            trial[fit].append(course)
            if fit != origin:
                trial_notes.append(
                    PlanChangeNote(
                        code=course.code,
                        action="moved",
                        from_term=origin,
                        to_term=fit,
                        reason="repair",
                    )
                )
        _fill_short_terms(trial, horizon, placeable, immovable, profile, catalog, trial_notes)
        fixed = Plan(terms=trial)
        remaining = validate_plan(fixed, profile, catalog)
        if not remaining and not trial_unplaced:
            return FixResult(plan=fixed, changes=tuple(trial_notes))
        if first is None:
            first = (remaining, trial_unplaced, trial_notes)
    assert first is not None
    remaining, still_unplaced, first_notes = first
    return FixResult(
        plan=None,
        changes=tuple(first_notes),
        conflict=_conflict(remaining, still_unplaced, profile, protected),
    )


def _feeders(
    ordered: list[tuple[PlannedCourse, str]], slots: _Slots, catalog: CatalogReader
) -> frozenset[str]:
    """Movable courses that another planned course's rule names (placed earliest in attempt 2)."""
    planned = [c.code for c, _ in ordered] + [c.code for cs in slots.values() for c in cs]
    named: set[str] = set()
    for code in planned:
        for kind in ("prerequisite", "corequisite"):
            stored = catalog.get_rule(code, kind)
            named |= rule_codes(stored.rule if stored else None)
    return frozenset(c.code for c, _ in ordered if c.code in named)


# --------------------------------------------------------------------------------------------


def _clean_up(
    plan: Plan, profile: StudentProfile, catalog: CatalogReader, notes: list[PlanChangeNote]
) -> list[tuple[PlannedCourse, str]]:
    """Remove unknown, already-taken, and duplicate codes (BR-FIX-2)."""
    taken = profile.taken()
    seen: set[str] = set()
    kept: list[tuple[PlannedCourse, str]] = []
    for term in sorted(plan.terms, key=term_key):
        for course in plan.terms[term]:
            if not catalog.has_course(course.code):
                notes.append(
                    PlanChangeNote(
                        code=course.code,
                        action="removed_unknown",
                        from_term=term,
                        reason="not in the loaded catalog",
                    )
                )
            elif course.code in taken:
                notes.append(
                    PlanChangeNote(
                        code=course.code,
                        action="removed_taken",
                        from_term=term,
                        reason="already completed or in progress",
                    )
                )
            elif course.code in seen:
                notes.append(
                    PlanChangeNote(
                        code=course.code,
                        action="removed_duplicate",
                        from_term=term,
                        reason="second copy of the same course",
                    )
                )
            else:
                seen.add(course.code)
                kept.append((course, term))
    return kept


def _fit_credits(
    course: PlannedCourse, catalog: CatalogReader, notes: list[PlanChangeNote]
) -> PlannedCourse:
    """Bring credits into the catalog range; refresh the stored range (CREDITS_OUT_OF_RANGE)."""
    info = catalog.get_course(course.code)
    if info is None:
        return course
    credits = min(max(course.credits, info.credits_min), info.credits_max)
    if credits != course.credits:
        notes.append(
            PlanChangeNote(
                code=course.code,
                action="credits_adjusted",
                reason=f"credits set to {credits}, within the catalog range",
            )
        )
    return course.model_copy(
        update={
            "credits": credits,
            "credits_min": info.credits_min,
            "credits_max": info.credits_max,
        }
    )


def _flexibility(placeable: list[str], catalog: CatalogReader) -> Callable[[str], int]:
    """Number of kinds of term (fall, spring) among `placeable` a course may be placed in."""
    latest = catalog.latest_term()

    def kinds(code: str) -> int:
        history = catalog.offering_terms(code)
        sample = {term_type(t): t for t in placeable}
        return sum(
            offering_status(code, t, history, latest).status != "wrong_term"
            for t in sample.values()
        )

    return kinds


def _dependency_order(
    movable: list[tuple[PlannedCourse, str]],
    horizon: list[str],
    rank_index: dict[str, int],
    catalog: CatalogReader,
    flexibility: Callable[[str], int] | None = None,
) -> list[tuple[PlannedCourse, str]]:
    """Courses a rule names come before the courses that need them; ties by term, rank, code.

    With `flexibility`, courses that fit fewer kinds of term come first (attempt 3).
    """

    def key(item: tuple[PlannedCourse, str]) -> tuple[int, int, int, str]:
        course, origin = item
        return (
            flexibility(course.code) if flexibility else 0,
            _index_of(origin, horizon),
            rank_index.get(course.code, len(rank_index)),
            course.code,
        )

    remaining = sorted(movable, key=key)
    codes = {course.code for course, _ in remaining}
    needs: dict[str, frozenset[str]] = {}
    for course, _ in remaining:
        named: frozenset[str] = frozenset()
        for kind in ("prerequisite", "corequisite"):
            stored = catalog.get_rule(course.code, kind)
            named |= rule_codes(stored.rule if stored else None)
        needs[course.code] = (named & codes) - {course.code}

    ordered: list[tuple[PlannedCourse, str]] = []
    done: set[str] = set()
    while remaining:
        ready = next((item for item in remaining if needs[item[0].code] <= done), remaining[0])
        remaining.remove(ready)  # remaining[0] breaks a cycle, if a rule graph ever has one
        ordered.append(ready)
        done.add(ready[0].code)
    return ordered


def _index_of(term: str, horizon: list[str]) -> int:
    if term in horizon:
        return horizon.index(term)
    return 0 if term_key(term) < term_key(horizon[0]) else len(horizon) - 1


def _codes_before(slots: _Slots, horizon: list[str], index: int) -> frozenset[str]:
    return frozenset(c.code for term in horizon[:index] for c in slots[term])


def _fits(
    course: PlannedCourse,
    target: str,
    slots: _Slots,
    horizon: list[str],
    immovable: set[str],
    profile: StudentProfile,
    catalog: CatalogReader,
) -> bool:
    """Whether `course` can go in `target` given what is already placed (step 5 checks)."""
    code = course.code
    index = horizon.index(target)
    if (
        offering_status(code, target, catalog.offering_terms(code), catalog.latest_term()).status
        == "wrong_term"
    ):
        return False
    if term_credits(slots[target]) + course.credits > profile.credit_max:
        return False
    taken = profile.taken()
    before = taken | _codes_before(slots, horizon, index)
    verdict = prereq_verdict(code, before, profile, catalog)
    if verdict.status is Status.NOT_MET:
        return False
    placed_at = {c.code: i for i, term in enumerate(horizon) for c in slots[term]}
    if verdict.status is Status.NEEDS_REVIEW:
        stored = catalog.get_rule(code, "prerequisite")
        named = rule_codes(stored.rule if stored else None)
        if any(placed_at.get(c, -1) >= index for c in named):
            return False
    through = before | {c.code for c in slots[target]} | {code}
    coreq = coreq_verdict(code, through, profile, catalog)
    if coreq is not None and coreq.status is Status.NOT_MET:
        return False
    for other, other_index in placed_at.items():  # must come before immovable dependents
        if other not in immovable:
            continue
        pre = catalog.get_rule(other, "prerequisite")
        if code in rule_codes(pre.rule if pre else None) and index >= other_index:
            return False
        co = catalog.get_rule(other, "corequisite")
        if code in rule_codes(co.rule if co else None) and index > other_index:
            return False
    return not overlap_partners(code, frozenset(placed_at) | taken, catalog)


def _first_fit(
    course: PlannedCourse,
    origin: str,
    slots: _Slots,
    horizon: list[str],
    placeable: list[str],
    immovable: set[str],
    profile: StudentProfile,
    catalog: CatalogReader,
    earliest: bool = False,
) -> str | None:
    """Nearest placeable term to the course's current term where it fits (BR-FIX-5).

    With `earliest`, the earliest term where it fits instead (attempt 2).
    """
    start = _index_of(origin, horizon)
    if earliest:
        candidates = sorted(placeable, key=horizon.index)
    else:
        candidates = sorted(
            placeable, key=lambda t: (abs(horizon.index(t) - start), horizon.index(t))
        )
    for term in candidates:
        if _fits(course, term, slots, horizon, immovable, profile, catalog):
            return term
    return None


def _fill_short_terms(
    slots: _Slots,
    horizon: list[str],
    placeable: list[str],
    immovable: set[str],
    profile: StudentProfile,
    catalog: CatalogReader,
    notes: list[PlanChangeNote],
) -> None:
    """Move courses into terms under the credit minimum when that improves the plan (step 6).

    A move counts as an improvement when it lowers the number of violations, or keeps it and
    lowers the total credit shortfall. Counting violations alone rejects every partial fill:
    one 3-credit course does not lift an empty term to the minimum, so the term stayed empty
    even when other terms had credits to spare (Build and Test, live run 2026-12-17).
    """
    attempts = (sum(len(v) for v in slots.values()) + 1) * len(horizon)
    current = _fill_score(slots, placeable, profile, catalog)
    while attempts > 0 and current[0]:
        attempts -= 1
        moved = False
        for short in placeable:
            if term_credits(slots[short]) >= profile.credit_min:
                continue
            i = horizon.index(short)

            def distance(term: str, i: int = i) -> tuple[int, int]:
                return (abs(horizon.index(term) - i), horizon.index(term))

            donors = sorted((t for t in placeable if t != short), key=distance)
            for donor in donors:
                for course in sorted(slots[donor], key=lambda c: c.code):
                    if course.code in immovable:
                        continue
                    if term_credits(slots[donor]) - course.credits < profile.credit_min:
                        continue
                    trial = {t: [c for c in cs if c is not course] for t, cs in slots.items()}
                    trial[short].append(course)
                    count = _fill_score(trial, placeable, profile, catalog)
                    if _improves(count, current):
                        slots.clear()
                        slots.update(trial)
                        current = count
                        notes.append(
                            PlanChangeNote(
                                code=course.code,
                                action="moved",
                                from_term=donor,
                                to_term=short,
                                reason="credit minimum",
                            )
                        )
                        moved = True
                        break
                if moved:
                    break
            if moved:
                break
        if not moved:
            return


def _fill_score(
    slots: _Slots, placeable: list[str], profile: StudentProfile, catalog: CatalogReader
) -> tuple[int, int, frozenset[tuple[str, str | None, str | None]]]:
    """(violations, credits missing below the minimum, the non-credit violations).

    A fill move is kept only if it adds no non-credit violation (wrong term, prerequisite,
    overlap, ...): trading one of those for a fuller term would hide a real problem.
    """
    violations = validate_plan(Plan(terms=slots), profile, catalog)
    shortfall = sum(max(0, profile.credit_min - term_credits(slots[t])) for t in placeable)
    others = frozenset(
        (v.kind.value, v.course, v.term)
        for v in violations
        if v.kind is not ViolationKind.CREDITS_UNDER
    )
    return len(violations), shortfall, others


def _improves(
    new: tuple[int, int, frozenset[tuple[str, str | None, str | None]]],
    old: tuple[int, int, frozenset[tuple[str, str | None, str | None]]],
) -> bool:
    return new[2] <= old[2] and (new[0], new[1]) < (old[0], old[1])


def _conflict(
    remaining: list[Violation],
    unplaced: list[str],
    profile: StudentProfile,
    protected: frozenset[str],
) -> PlanConflict:
    """A conflict with the relax options of domain-entities.md 3.7 (BR-FIX-8)."""
    immovable = set(profile.fixed) | set(protected)
    involved = sorted({v.course for v in remaining if v.course} | set(unplaced))
    movable = [c for c in involved if c not in immovable]
    options: list[RelaxOption] = []
    credit_kinds = {K.CREDITS_OVER, K.CREDITS_UNDER}
    if unplaced or any(v.kind in credit_kinds for v in remaining):
        options.append(
            RelaxOption(
                kind="credit_range", credit_min=profile.credit_min, credit_max=profile.credit_max
            )
        )
    options.append(RelaxOption(kind="number_of_courses", courses=tuple(movable)))
    extra = extension_term(profile)
    if extra is not None:
        options.append(RelaxOption(kind="add_semester", term=extra))
    for code in sorted({v.course for v in remaining if v.course in profile.fixed}):
        if code is not None:
            options.append(
                RelaxOption(kind="move_fixed_course", courses=(code,), term=profile.fixed[code])
            )
    if remaining:
        summary = remaining[0].detail
    else:
        summary = f"{len(unplaced)} course(s) could not be placed: {', '.join(sorted(unplaced))}."
    return PlanConflict(
        violations=tuple(remaining),
        courses=tuple(involved),
        unplaced=tuple(sorted(set(unplaced))),
        summary=summary,
        options=tuple(options),
    )
