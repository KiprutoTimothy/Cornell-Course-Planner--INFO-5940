from fastapi.testclient import TestClient

from course_planner.web.app import create_app


def test_markdown_export_is_streamed() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/export/markdown")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment" in response.headers["content-disposition"]
