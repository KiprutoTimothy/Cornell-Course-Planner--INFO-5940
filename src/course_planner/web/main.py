"""Production entry point: the web app on U4's real services.

Docker runs `uvicorn --factory course_planner.web.main:create_production_app`. Set
`COURSE_PLANNER_FAKE_SERVICES=1` to serve U5's development fakes instead (no index or model
needed). `course_planner.web.app:create_app()` keeps fake mode as its default for tests.
"""

import os

from fastapi import FastAPI

from course_planner.config import get_settings
from course_planner.web.app import create_app
from course_planner.web.composition import build_services
from course_planner.web.dependencies import session_store

FAKE_SERVICES_ENV = "COURSE_PLANNER_FAKE_SERVICES"


def create_production_app() -> FastAPI:
    if os.environ.get(FAKE_SERVICES_ENV) == "1":
        return create_app()
    services = build_services(get_settings())
    session_store.on_remove.append(services.revision.end_session)  # FR-1.7: nothing kept
    return create_app(
        services.overrides(), fake_service_mode=False, startup_tasks=[services.warm_up]
    )
