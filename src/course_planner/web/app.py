import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from course_planner.web.dependencies import (
    HealthService,
    get_career_service,
    get_export_service,
    get_health_service,
    get_planning_service,
    get_profile_service,
    get_revision_service,
    get_session,
)
from course_planner.web.errors import (
    generic_error_handler,
    request_validation_error_handler,
)
from course_planner.web.health import router as health_router
from course_planner.web.routes.career import router as career_router
from course_planner.web.routes.chat import router as chat_router
from course_planner.web.routes.checklist import router as checklist_router
from course_planner.web.routes.export import router as export_router
from course_planner.web.routes.planning import router as planning_router
from course_planner.web.routes.profile import router as profile_router
from course_planner.web.security import SecurityMiddleware
from course_planner.web.session import SessionState

WEB_ROOT = Path(__file__).parent
templates = Jinja2Templates(directory=WEB_ROOT / "templates")
SESSION_DEPENDENCY = Depends(get_session)


def create_app(
    service_overrides: Mapping[Callable[..., object], Callable[..., object]] | None = None,
    *,
    fake_service_mode: bool = True,
    startup_tasks: Sequence[Callable[[], Coroutine[Any, Any, None]]] = (),
) -> FastAPI:
    """Build the app. `startup_tasks` run in the background after startup (model warm-up)."""
    overrides = dict(service_overrides or {})

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if not fake_service_mode:
            required_providers = (
                get_profile_service,
                get_career_service,
                get_planning_service,
                get_revision_service,
                get_health_service,
                get_export_service,
            )
            missing = [
                provider.__name__ for provider in required_providers if provider not in overrides
            ]
            if missing:
                raise RuntimeError(
                    "Real service mode requires explicit providers for: " + ", ".join(missing)
                )
            health_service = cast(HealthService, overrides[get_health_service]())
            health_service.startup_check()
        running: list[asyncio.Task[None]] = [asyncio.create_task(t()) for t in startup_tasks]
        yield
        for task in running:
            task.cancel()

    app = FastAPI(
        title="Cornell Course Planner",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.fake_service_mode = fake_service_mode
    app.dependency_overrides.update(overrides)
    app.add_middleware(SecurityMiddleware)
    app.include_router(health_router)
    app.include_router(profile_router)
    app.include_router(checklist_router)
    app.include_router(career_router)
    app.include_router(planning_router)
    app.include_router(chat_router)
    app.include_router(export_router)
    app.mount("/static", StaticFiles(directory=WEB_ROOT / "static"), name="static")
    app.add_exception_handler(Exception, generic_error_handler)
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)

    @app.get("/")
    async def index(
        request: Request,
        session: SessionState = SESSION_DEPENDENCY,
    ) -> Response:
        template_response = templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"request": request, "session": session},
        )
        return template_response

    return app


app = create_app()
