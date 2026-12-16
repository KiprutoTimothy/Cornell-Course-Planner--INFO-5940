# ruff: noqa: B008

from fastapi import APIRouter, Depends, Response

from course_planner.web.dependencies import HealthService, get_health_service
from course_planner.web.models import HealthView

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/deep")
async def deep_health(
    response: Response,
    service: HealthService = Depends(get_health_service),
) -> HealthView:
    view = await service.deep()
    if view.status != "ok":
        response.status_code = 503
    return view
