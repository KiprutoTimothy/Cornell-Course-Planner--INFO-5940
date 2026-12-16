from html.parser import HTMLParser

from fastapi.testclient import TestClient

from course_planner.web.app import create_app


class FormControlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.control_ids: set[str] = set()
        self.labelled_ids: set[str] = set()
        self.nested_control_ids: set[str] = set()
        self.controls_without_id = 0
        self._label_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "label":
            self._label_depth += 1
            if label_for := attributes.get("for"):
                self.labelled_ids.add(label_for)
        if tag in {"input", "select", "textarea"}:
            if tag == "input" and attributes.get("type") == "hidden":
                return
            if control_id := attributes.get("id"):
                self.control_ids.add(control_id)
                if self._label_depth:
                    self.nested_control_ids.add(control_id)
            else:
                self.controls_without_id += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "label":
            self._label_depth = max(0, self._label_depth - 1)


def test_visible_form_controls_have_labels_and_native_keyboard_semantics() -> None:
    with TestClient(create_app()) as client:
        responses = [
            client.get("/profile"),
            client.get("/career"),
            client.get("/plan"),
            client.get("/chat"),
            client.get("/prerequisites/CS 4780"),
        ]
        stylesheet = client.get("/static/style.css")

    for response in responses:
        parser = FormControlParser()
        parser.feed(response.text)
        assert parser.controls_without_id == 0
        assert parser.control_ids <= parser.labelled_ids | parser.nested_control_ids
        assert 'role="button"' not in response.text

    assert any("career-goal" in response.text for response in responses)
    assert ":focus-visible" in stylesheet.text
