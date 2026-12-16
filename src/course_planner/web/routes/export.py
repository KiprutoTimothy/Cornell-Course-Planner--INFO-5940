# ruff: noqa: B008

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from course_planner.web.dependencies import ExportService, get_export_service, get_locked_session
from course_planner.web.session import SessionState

router = APIRouter(prefix="/export", tags=["export"])


@router.get("/markdown")
async def export_markdown(
    session: SessionState = Depends(get_locked_session),
    service: ExportService = Depends(get_export_service),
) -> StreamingResponse:
    filename = f"course-plan-{datetime.now(UTC).date().isoformat()}.md"
    return StreamingResponse(
        service.export_markdown(session),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
