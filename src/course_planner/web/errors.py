import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

TEMPLATES = Jinja2Templates(directory=Path(__file__).with_name("templates"))
logger = logging.getLogger("course_planner.web")


async def request_validation_error_handler(
    request: Request,
    exc: Exception,
) -> HTMLResponse:
    del exc
    return HTMLResponse(
        TEMPLATES.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={
                "status_code": 422,
                "message": "Please correct the invalid or missing form fields.",
            },
        ).body,
        status_code=422,
    )


def validation_error_response(
    request: Request,
    templates: Jinja2Templates,
    exc: ValidationError,
) -> HTMLResponse:
    message = "; ".join(error["msg"] for error in exc.errors())
    return templates.TemplateResponse(
        request=request,
        name="partials/error.html",
        context={"status_code": 422, "message": message},
        status_code=422,
    )


async def generic_error_handler(request: Request, exc: Exception) -> HTMLResponse:
    status_code = getattr(exc, "status_code", 500)
    message = getattr(exc, "detail", None) if status_code != 500 else None
    if status_code == 500:
        logger.error(
            json.dumps(
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "request_id": request.scope.get("state", {}).get("request_id", ""),
                    "level": "ERROR",
                    "event": "unhandled_application_error",
                    "exception_type": type(exc).__name__,
                },
                separators=(",", ":"),
            )
        )
    return HTMLResponse(
        TEMPLATES.TemplateResponse(
            request=request,
            name="partials/error.html",
            context={"request": request, "status_code": status_code, "message": message},
        ).body,
        status_code=status_code,
    )
