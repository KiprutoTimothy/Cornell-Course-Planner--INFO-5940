# ruff: noqa: B008

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from course_planner.web.dependencies import (
    CareerService,
    get_career_service,
    get_locked_session,
    get_session,
)
from course_planner.web.errors import validation_error_response
from course_planner.web.models import (
    CareerCompareForm,
    CareerForm,
    FollowUpForm,
    GoalView,
    SkillEditForm,
)
from course_planner.web.security import verify_csrf
from course_planner.web.session import SessionState

router = APIRouter(prefix="/career", tags=["career"])
templates = Jinja2Templates(directory=Path(__file__).parents[1] / "templates")


@router.get("")
async def career_page(
    request: Request,
    session: SessionState = Depends(get_session),
) -> HTMLResponse:
    response = templates.TemplateResponse(
        request=request,
        name="career.html",
        context={
            "csrf_token": session.csrf_token,
            "career_goal": session.career_goal,
            "skills": session.skills,
            "skill_source": session.skill_source,
            "view": GoalView(
                skills=session.skills,
                source=session.skill_source,
            ),
        },
    )
    return response


@router.post("/goal")
async def submit_goal(
    request: Request,
    goal: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: CareerService = Depends(get_career_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = CareerForm.model_validate({"goal": goal, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = await service.submit_goal(session, form.goal)
    return templates.TemplateResponse(
        request=request,
        name="partials/skills.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/follow-up")
async def submit_follow_up(
    request: Request,
    answer: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: CareerService = Depends(get_career_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = FollowUpForm.model_validate({"answer": answer, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = await service.submit_goal(session, form.answer)
    return templates.TemplateResponse(
        request=request,
        name="partials/skills.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/skills")
async def edit_skills(
    request: Request,
    skills: str = Form(""),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: CareerService = Depends(get_career_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = SkillEditForm.model_validate({"skills": skills, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = service.edit_skills(session, form)
    return templates.TemplateResponse(
        request=request,
        name="partials/skills.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/compare")
async def compare_careers(
    request: Request,
    careers: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: CareerService = Depends(get_career_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = CareerCompareForm.model_validate({"careers": careers, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view = await service.compare(session, form.career_list())
    return templates.TemplateResponse(
        request=request,
        name="partials/career-comparison.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/select")
async def select_career(
    request: Request,
    goal: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: CareerService = Depends(get_career_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = CareerForm.model_validate({"goal": goal, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    view: GoalView = await service.submit_goal(session, form.goal)
    return templates.TemplateResponse(
        request=request,
        name="partials/skills.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )
