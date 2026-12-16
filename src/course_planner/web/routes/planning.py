# ruff: noqa: B008

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from course_planner.web.dependencies import (
    PlanningService,
    get_locked_session,
    get_planning_service,
    get_session,
)
from course_planner.web.errors import validation_error_response
from course_planner.web.models import ConflictChoiceForm, ConflictView, PlanView
from course_planner.web.security import verify_csrf
from course_planner.web.session import SessionState

router = APIRouter(prefix="/plan", tags=["plan"])
templates = Jinja2Templates(directory=Path(__file__).parents[1] / "templates")


@router.get("")
async def plan_page(
    request: Request,
    session: SessionState = Depends(get_session),
) -> HTMLResponse:
    response = templates.TemplateResponse(
        request=request,
        name="plan.html",
        context={"csrf_token": session.csrf_token},
    )
    return response


@router.post("")
async def create_plan(
    request: Request,
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: PlanningService = Depends(get_planning_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    view = await service.create_plan(session)
    _remember_conflict_choices(session, view)
    name = "partials/conflict.html" if isinstance(view, ConflictView) else "partials/plan.html"
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/resolve")
async def resolve_conflict(
    request: Request,
    choice: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: PlanningService = Depends(get_planning_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = ConflictChoiceForm.model_validate({"choice": choice, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    if form.choice not in session.pending_conflict_choices:
        return templates.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={"status_code": 422, "message": "Choose one of the displayed options."},
            status_code=422,
        )
    view = await service.resolve_conflict(session, form.choice)
    _remember_conflict_choices(session, view)
    name = "partials/conflict.html" if isinstance(view, ConflictView) else "partials/plan.html"
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={"view": view, "csrf_token": session.csrf_token},
    )


def _remember_conflict_choices(
    session: SessionState,
    view: PlanView | ConflictView,
) -> None:
    if isinstance(view, ConflictView):
        session.pending_conflict_choices = {
            option.choice for option in view.options if option.choice
        }
    else:
        session.pending_conflict_choices.clear()
