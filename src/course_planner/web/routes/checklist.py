# ruff: noqa: B008

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi import Path as PathParam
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
from course_planner.web.models import ChecklistForm
from course_planner.web.security import verify_csrf
from course_planner.web.session import SessionState

router = APIRouter(prefix="/prerequisites", tags=["prerequisites"])
templates = Jinja2Templates(directory=Path(__file__).parents[1] / "templates")


@router.get("/confirmed")
async def confirmed(
    request: Request,
    session: SessionState = Depends(get_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    view = service.list_confirmed(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/confirmed-list.html",
        context={"view": view},
    )


@router.get("/{code}")
async def checklist(
    request: Request,
    code: str = PathParam(..., pattern=r"^[A-Z]{2,5} \d{4}$"),
    session: SessionState = Depends(get_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    view = service.get_checklist(session, code)
    return templates.TemplateResponse(
        request=request,
        name="partials/checklist.html",
        context={"view": view, "csrf_token": session.csrf_token},
    )


@router.post("/{code}/confirm")
async def confirm(
    request: Request,
    code: str = PathParam(..., pattern=r"^[A-Z]{2,5} \d{4}$"),
    checked: list[str] = Form(default=[]),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: ProfileService = Depends(get_profile_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = ChecklistForm.model_validate(
            {
                "code": code,
                "checked": checked,
                "csrf_token": csrf_token,
            }
        )
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    available = service.get_checklist(session, form.code)
    selected = set(form.checked)
    available_ids = {item.item_id for item in available.items}
    if not selected.issubset(available_ids):
        return templates.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={"status_code": 422, "message": "Select only displayed checklist items."},
            status_code=422,
        )
    unchecked_items = [
        item.item_id for item in available.items if item.checked and item.item_id not in selected
    ]
    view = service.confirm_prerequisites(
        session,
        form.code,
        form.checked,
        unchecked_items,
    )
    return templates.TemplateResponse(
        request=request,
        name="partials/confirmed-prerequisites.html",
        context={"view": view},
    )
