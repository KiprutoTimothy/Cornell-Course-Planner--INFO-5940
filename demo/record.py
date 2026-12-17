"""Record both MVP journeys and the supporting features: python record.py script.json [url].

Writes <workdir>/raw.webm + marks.json for the demo-video skill's assemble.py. The app must run on
the real services (uvicorn --factory course_planner.web.main:create_production_app) with Ollama up.
All personas and inputs are fictional. Prints a STEP line per model-dependent outcome so the
narration can be checked against what was actually on screen.
"""

import os
import sys
from pathlib import Path

SKILL = Path(os.environ.get("DEMO_VIDEO_SKILL", Path.home() / ".claude/skills/demo-video"))
sys.path.insert(0, str(SKILL / "scripts"))
from demolib import Recorder, script_arg  # noqa: E402

URL = (sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000/").rstrip("/")
LONG = 900_000  # model calls take minutes on a laptop
TYPE = 22  # ms per key
PLAN_DONE = "#plan-result [data-testid=plan-result], #plan-result [data-testid=plan-conflict], #plan-result [role=alert]"
CHAT_DONE = "#chat-result [data-testid=chat-response], #chat-result [role=alert]"
FOLLOW_UP = (
    "The business and user-facing side: deciding what machine learning features to build in consumer apps, "
    "at a large tech company."
)

EXPORT_JS = """async () => { const t = await (await fetch('/export/markdown')).text();
  document.querySelector('main').innerHTML = '<h1>Exported plan (Markdown)</h1><pre id="export" ' +
    'style="white-space:pre-wrap;font:15px/1.45 ui-monospace,Consolas,monospace;background:#f4f4f4;padding:20px;' +
    'border-radius:8px"></pre>'; document.getElementById('export').textContent = t; }"""


def step(msg: str) -> None:
    print("STEP", msg, flush=True)


def main() -> None:
    with Recorder(script_arg()) as r:
        p = r.page
        hold = r.hold
        r.hold = lambda cid, pad=2.5: hold(cid, pad)  # a breath between chapters (7-minute cut)
        # htmx drops error responses by default; swap them in so a failed model call is detected.
        p.add_init_script("""document.addEventListener('htmx:beforeSwap', e => {
            if (e.detail.xhr.status >= 400) { e.detail.shouldSwap = true; e.detail.isError = false; } });""")

        def go(path: str) -> None:
            p.goto(URL + path)
            p.wait_for_load_state("networkidle")

        def type_into(sel: str, value: str) -> None:
            p.click(sel)
            p.fill(sel, "")
            p.keyboard.type(value, delay=TYPE)

        def profile(kind, program, college, year, grad, lo, hi, completed) -> None:
            go("/profile")
            p.select_option("#student-type", kind)
            type_into("#program", program)
            type_into("#college", college)
            type_into("#year", year)
            type_into("#graduation-term", grad)
            type_into("#credit-min", str(lo))
            type_into("#credit-max", str(hi))
            p.click("[data-testid=profile-save]")
            p.wait_for_load_state("networkidle")
            r.wait(0.6)
            go("/profile")
            r.glide("[data-testid=courses-form]", 0.8)
            type_into("#completed", completed)
            p.click("[data-testid=courses-save]")
            p.wait_for_selector("#courses-result :first-child", timeout=30_000)
            r.glide("#courses-result", 0.8)

        def model_step(button: str, target: str, done: str, attempts: int = 3) -> None:
            """Click and wait for the model; a 5xx (timeout, open breaker) is retried inside the sped-up span."""

            def until() -> None:
                for attempt in range(attempts):
                    p.wait_for_selector(f"{target} {done}, {target} [role=alert]", timeout=LONG)
                    if p.locator(f"{target} {done}").count() or attempt == attempts - 1:
                        return
                    step(f"retrying {button}: {p.inner_text(target)[:150]!r}")
                    p.evaluate("t => { document.querySelector(t).innerHTML = ''; }", target)
                    p.wait_for_timeout(35_000)  # let the app's circuit breaker close (30 s)
                    p.click(button)

            r.wait_span(lambda: p.click(button), until)

        def answer_follow_ups(answer: str, rounds: int = 3) -> None:
            """BR-GOL: a broad goal gets follow-up questions; answer until skills are mapped."""
            for _ in range(rounds):
                if p.locator("#career-result [data-testid=skill-list]").count():
                    return
                if not p.locator("#career-follow-up-answer").count():
                    step(f"no skills and no follow-up form: {p.inner_text('#career-result')[:300]!r}")
                    return
                step(f"follow-up: {p.inner_text('#career-result')[:300]!r}")
                r.glide("#career-follow-up-answer", 0.8)
                type_into("#career-follow-up-answer", answer)
                before = p.inner_text("#career-result")
                r.wait_span(lambda: p.click("[data-testid=career-follow-up-submit]"),
                            lambda: p.wait_for_function(
                                "b => document.querySelector('#career-result').innerText !== b",
                                arg=before, timeout=LONG))

        def chat(message: str) -> None:
            go("/chat")
            type_into("#chat-message", message)
            model_step("[data-testid=chat-submit]", "#chat-result", "[data-testid=chat-response]")
            r.glide("#chat-result", 1.0)
            step(f"chat {message!r}: {p.inner_text('#chat-result')[:300]!r}")

        def create_plan() -> str:
            go("/plan")
            model_step("[data-testid=plan-create]", "#plan-result",
                       "[data-testid=plan-result], [data-testid=plan-conflict]")
            kind = "conflict" if p.locator("#plan-result [data-testid=plan-conflict]").count() else (
                "plan" if p.locator("#plan-result [data-testid=plan-result]").count() else "error")
            step(f"plan: {kind}: {p.inner_text('#plan-result')[:300]!r}")
            return kind

        go("/")
        r.begin()

        r.chapter("c1")
        r.wait(1.0)
        r.hold("c1")

        r.chapter("c2")
        r.glide("main", 2.0)
        r.hold("c2")

        # Journey 1: Maya -------------------------------------------------------------------
        r.chapter("c3")
        profile("undergraduate", "Information Science", "Arts and Sciences", "Junior", "FA28", 12, 17,
                "CS 1110, CS 2110, INFO 1300, INFO 2950, MATH 1920, STSCI 2150")
        r.hold("c3")

        r.chapter("c4")
        r.glide("[data-testid=constraints-form]", 1.0)
        type_into("#interests", "health data")
        p.click("[data-testid=constraints-save]")
        p.wait_for_selector("#constraints-result :first-child", timeout=30_000)
        r.glide("#constraints-result", 0.6)
        r.hold("c4")

        r.chapter("c5")
        go("/career")
        type_into("#career-goal", "data scientist at a hospital or health tech company")
        model_step("[data-testid=career-submit]", "#career-result", "[data-testid=career-skills]")
        answer_follow_ups("Analytics on patient and hospital data.")
        r.glide("#career-result ul", 1.2)
        r.hold("c5")

        r.chapter("c6")
        skills = p.input_value("#skill-list").splitlines()
        r.glide("#skill-list", 0.8)
        p.fill("#skill-list", "\n".join([*skills[:-1], "survey methods"]))
        p.click("[data-testid=skill-edit-submit]")
        p.wait_for_selector("#career-result:has-text('survey methods')", timeout=30_000)
        r.glide("#career-result ul", 0.8)
        r.hold("c6")

        r.chapter("c7")
        kind = create_plan()
        r.glide("#plan-result", 1.0, align="top")
        r.hold("c7")

        r.chapter("c8")
        r.glide("[data-testid=planned-course-2]", 2.0)
        uncertain = p.locator("#plan-result li:has-text('Uncertain')")
        if uncertain.count():
            r.glide("#plan-result li:has-text('Uncertain')", 2.0)
        r.hold("c8")

        r.chapter("c9")
        review = p.locator("#plan-result li:has-text('Prerequisites: Needs review') a:has-text('Review prerequisites')")
        if kind == "plan" and review.count():
            r.glide("#plan-result li:has-text('Prerequisites: Needs review')", 1.2)
            r.wait(0.8)
            review.first.click()
        else:
            step("no Needs review course in the plan; opening ORIE 3120's checklist")
            go("/prerequisites/ORIE%203120")
        p.wait_for_load_state("networkidle")
        step(f"checklist: {p.inner_text('body')[:300]!r}")
        r.hold("c9")

        r.chapter("c10")
        for box in p.locator("[data-testid=checklist] input[type=checkbox]").all():
            if not box.is_checked():
                box.check()
                r.wait(0.4)
        p.click("[data-testid=checklist-save]")
        p.wait_for_selector("#confirmed-result :first-child", timeout=30_000)
        step(f"confirmed: {p.inner_text('#confirmed-result')[:200]!r}")
        r.hold("c10")

        r.chapter("c11")
        go("/profile")
        r.glide("[data-testid=constraints-form]", 1.0)
        type_into("#unavailable-terms", "FA27")
        p.click("[data-testid=constraints-save]")
        p.wait_for_selector("#constraints-result :first-child", timeout=30_000)
        r.wait(0.6)
        create_plan()
        r.glide("#plan-result", 1.0, align="top")
        r.wait(0.8)
        r.glide("#plan-result h2:nth-of-type(2)", 1.5, align="top")
        r.hold("c11")

        r.chapter("c12")
        chat("Do I meet the prerequisites for CS 4780?")
        r.hold("c12")

        r.chapter("c13")
        go("/plan")
        p.evaluate(EXPORT_JS)
        r.wait(0.6)
        r.glide("#export", 2.0)
        r.hold("c13")

        # Journey 2: Daniel (a fresh session) -----------------------------------------------
        r.ctx.clear_cookies()
        r.chapter("c14")
        profile("masters", "MPS in Information Science", "Computing and Information Science", "First year",
                "FA27", 15, 18, "STSCI 2150, CS 1110")
        r.hold("c14")

        r.chapter("c15")
        go("/career")
        type_into("#career-goal", "product manager for AI products")
        model_step("[data-testid=career-submit]", "#career-result", "[data-testid=career-skills]")
        answer_follow_ups(FOLLOW_UP)
        step(f"daniel skills: {p.inner_text('#career-result')[:300]!r}")
        r.glide("#career-result ul", 1.0)
        r.hold("c15")

        r.chapter("c16")
        r.glide("[data-testid=career-compare-form]", 1.0)
        type_into("#career-comparison-list", "AI product manager\nData scientist\nUX researcher")
        model_step("[data-testid=career-compare-submit]", "#comparison-result", "[data-testid=career-comparison]")
        r.glide("#comparison-result", 1.5)
        step(f"compare: {p.inner_text('#comparison-result')[:300]!r}")
        r.hold("c16")

        r.chapter("c17")
        go("/prerequisites/CS%205780")
        step(f"daniel CS 5780: {p.inner_text('body')[:300]!r}")
        r.hold("c17")

        r.chapter("c18")
        kind = create_plan()
        if kind == "conflict":
            r.glide("#plan-result", 1.0)
            r.wait(1.5)
            option = p.locator("#plan-result button:has-text('Add a semester')")
            option = option if option.count() else p.locator("#plan-result button").first
            step(f"resolving with: {option.first.inner_text()!r}")
            before = p.inner_text("#plan-result")
            r.wait_span(lambda: option.first.click(),
                        lambda: p.wait_for_function(
                            "b => document.querySelector('#plan-result').innerText !== b", arg=before,
                            timeout=LONG))
            step(f"after resolve: {p.inner_text('#plan-result')[:300]!r}")
        r.glide("#plan-result", 1.0, align="top")
        r.hold("c18")

        r.chapter("c19")
        chat("Why does each course in my plan matter for product management?")
        r.hold("c19")

        r.chapter("c20")
        go("/health/deep")
        r.wait(1.0)
        r.hold("c20")

        r.chapter("c21")
        go("/")
        r.hold("c21", 2.0)


if __name__ == "__main__":
    main()
