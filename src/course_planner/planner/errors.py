"""Typed planner errors with fixed public messages (BR-ERR-1, SECURITY-05, SECURITY-15)."""


class PlannerInputError(ValueError):
    """Invalid planner input. `public_message` is safe to show to the student.

    It subclasses ValueError so Pydantic validators can raise it; the message is built only
    from fixed templates with codes, terms, and numbers, never from free text.
    """

    def __init__(self, public_message: str) -> None:
        super().__init__(public_message)
        self.public_message = public_message


def term_outside_horizon(term: str, allowed: list[str]) -> PlannerInputError:
    return PlannerInputError(f"{term} is outside the plan. Allowed terms: {', '.join(allowed)}.")


def graduation_too_early(term: str) -> PlannerInputError:
    return PlannerInputError(f"Graduation term {term} is before SP27, the first planned term.")


def credit_range_invalid(credit_min: int, credit_max: int) -> PlannerInputError:
    return PlannerInputError(
        f"Credit range {credit_min} to {credit_max} is not valid. Use whole numbers from 1 to 30,"
        " with the minimum not above the maximum."
    )


def too_many_codes(limit: int) -> PlannerInputError:
    return PlannerInputError(f"Enter at most {limit} course codes.")


def course_not_in_catalog(code: str) -> PlannerInputError:
    return PlannerInputError(f"{code} is not in the loaded catalog.")


def course_not_in_plan(code: str) -> PlannerInputError:
    return PlannerInputError(f"{code} is not in your plan.")


def course_already_planned(code: str) -> PlannerInputError:
    return PlannerInputError(f"{code} is already in your plan.")


def course_already_taken(code: str) -> PlannerInputError:
    return PlannerInputError(f"{code} is already in your completed or in-progress courses.")


def credits_out_of_range(code: str, credits: int, low: int, high: int) -> PlannerInputError:
    return PlannerInputError(f"{code} can be taken for {low} to {high} credits, not {credits}.")


def change_incomplete(action: str) -> PlannerInputError:
    return PlannerInputError(f"The '{action}' change is missing a course or term.")


def invalid_profile_value(field: str) -> PlannerInputError:
    return PlannerInputError(f"The value for '{field}' is not valid.")
