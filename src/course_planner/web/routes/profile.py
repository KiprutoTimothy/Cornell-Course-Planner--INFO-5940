# ruff: noqa: B008

from collections.abc import Mapping
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from course_planner.web.dependencies import (
    ProfileService,
    get_locked_session,
    get_profile_service,
    get_session,
)
from course_planner.web.errors import validation_error_response
from course_planner.web.models import ConstraintsForm, CoursesForm, ProfileForm
from course_planner.web.security import verify_csrf
from course_planner.web.session import SessionState

router = APIRouter(prefix="/profile", tags=["profile"])
templates = Jinja2Templates(directory=Path(__file__).parents[1] / "templates")


@router.get("")
async def profile_page(
    request: Request,
    session: SessionState = Depends(get_session),
) -> HTMLResponse:
    response = templates.TemplateResponse(
        request=request,
        name="profile.html",
        context=_profile_context(session, {}, session.profile_data),
    )
    return response


@router.post("")
async def update_profile(
    request: Request,
    student_type: str = Form(""),
    program: str = Form(""),
    college: str = Form(""),
    year: str = Form(""),
    graduation_term: str = Form(""),
    credit_min: str = Form(""),
    credit_max: str = Form(""),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    values = {
        "student_type": student_type,
        "program": program,
        "college": college,
        "year": year,
        "graduation_term": graduation_term,
        "credit_min": credit_min,
        "credit_max": credit_max,
    }
    try:
        form = ProfileForm.model_validate(values)
    except ValidationError as exc:
        errors = {
            str(error["loc"][0] if error["loc"] else "__root__"): error["msg"].replace(
                "Value error, ", ""
            )
            for error in exc.errors()
        }
        return templates.TemplateResponse(
            request=request,
            name="profile.html",
            context=_profile_context(session, errors, values),
            status_code=422,
        )
    view = service.update_profile(session, form)
    return templates.TemplateResponse(
        request=request,
        name="partials/profile-success.html",
        context={"view": view},
    )


@router.post("/courses")
async def update_courses(
    request: Request,
    completed: str = Form(""),
    in_progress: str = Form(""),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = CoursesForm.model_validate(
            {
                "completed": completed,
                "in_progress": in_progress,
                "csrf_token": csrf_token,
            }
        )
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = service.set_courses(session, form.completed, form.in_progress)
    return templates.TemplateResponse(
        request=request,
        name="partials/course-list.html",
        context={"view": view},
    )


@router.post("/constraints")
async def update_constraints(
    request: Request,
    fixed_courses: str = Form(""),
    unavailable_terms: str = Form(""),
    interests: str = Form(""),
    avoid_topics: str = Form(""),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = ConstraintsForm.model_validate(
            {
                "fixed_courses": fixed_courses,
                "unavailable_terms": unavailable_terms,
                "interests": interests,
                "avoid_topics": avoid_topics,
                "csrf_token": csrf_token,
            }
        )
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = service.set_constraints(session, form)
    return templates.TemplateResponse(
        request=request,
        name="partials/constraints-success.html",
        context={"view": view},
    )


def _profile_context(
    session: SessionState,
    errors: dict[str, str],
    values: Mapping[str, object],
) -> dict[str, object]:
    return {
        "csrf_token": session.csrf_token,
        "errors": errors,
        "values": values,
        "completed": session.completed_courses,
        "in_progress": session.in_progress_courses,
        "fixed_courses": session.fixed_courses,
        "unavailable_terms": session.unavailable_terms,
        "interests": session.interests,
        "avoid_topics": session.avoid_topics,
    }
