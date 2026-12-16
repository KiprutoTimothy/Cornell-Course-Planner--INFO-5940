# ruff: noqa: B008

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from course_planner.web.dependencies import (
    RevisionService,
    get_locked_session,
    get_revision_service,
    get_session,
)
from course_planner.web.errors import validation_error_response
from course_planner.web.models import ChatForm
from course_planner.web.security import chat_rate_limiter, verify_csrf
from course_planner.web.session import SessionState

router = APIRouter(prefix="/chat", tags=["chat"])
templates = Jinja2Templates(directory=Path(__file__).parents[1] / "templates")


@router.get("")
async def chat_page(
    request: Request,
    session: SessionState = Depends(get_session),
) -> HTMLResponse:
    response = templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={"csrf_token": session.csrf_token},
    )
    return response


@router.post("")
async def send_message(
    request: Request,
    message: str = Form(...),
    csrf_token: str = Form(...),
    session: SessionState = Depends(get_locked_session),
    service: RevisionService = Depends(get_revision_service),
) -> HTMLResponse:
    verify_csrf(csrf_token, session.csrf_token)
    try:
        form = ChatForm.model_validate({"message": message, "csrf_token": csrf_token})
    except ValidationError as exc:
        return validation_error_response(request, templates, exc)
    if not chat_rate_limiter.check(session.session_id):
        return templates.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={
                "status_code": 429,
                "message": "Please wait before sending another chat request.",
            },
            status_code=429,
        )
    view = await service.handle_message(session, session.session_id, form.message)
    return templates.TemplateResponse(
        request=request,
        name="partials/chat.html",
        context={"view": view},
    )
