import asyncio
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from fastapi import HTTPException, Request, Response

from course_planner.web.security import chat_rate_limiter

if TYPE_CHECKING:
    from course_planner.planner import Plan, StudentProfile


@dataclass
class SessionState:
    session_id: str
    csrf_token: str
    last_active_at: float = field(default_factory=time.monotonic)
    profile: "StudentProfile | None" = None
    skills: list[str] = field(default_factory=list)
    plan: "Plan | None" = None
    profile_data: dict[str, object] = field(default_factory=dict)
    completed_courses: list[str] = field(default_factory=list)
    in_progress_courses: list[str] = field(default_factory=list)
    fixed_courses: list[str] = field(default_factory=list)
    unavailable_terms: list[str] = field(default_factory=list)
    interests: list[str] = field(default_factory=list)
    avoid_topics: list[str] = field(default_factory=list)
    career_goal: str = ""
    skill_source: Literal["reviewed", "ai-generated", "fixture"] = "fixture"
    awaiting_career_followup: bool = False
    confirmed_courses: set[str] = field(default_factory=set)
    confirmed_clauses: dict[str, set[str]] = field(default_factory=dict)
    pending_conflict_choices: set[str] = field(default_factory=set)
    # Real-service mode: U4's immutable SessionState for this session (set by web.real_services).
    agent_state: object | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class SessionStore:
    def __init__(self, max_sessions: int = 21, idle_timeout_s: float = 3600.0) -> None:
        self.max_sessions = max_sessions
        self.idle_timeout_s = idle_timeout_s
        self._sessions: OrderedDict[str, SessionState] = OrderedDict()
        # Called with the session id whenever a session is removed (U4 RevisionService.end_session).
        self.on_remove: list[Callable[[str], None]] = []

    def _remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        chat_rate_limiter.forget(session_id)
        for hook in self.on_remove:
            hook(session_id)

    def touch(self, session: SessionState) -> None:
        session.last_active_at = time.monotonic()
        self._sessions.move_to_end(session.session_id)

    def evict_expired(self) -> None:
        now = time.monotonic()
        expired = [
            session_id
            for session_id, state in self._sessions.items()
            if now - state.last_active_at >= self.idle_timeout_s and not state.lock.locked()
        ]
        for session_id in expired:
            self._remove(session_id)

    def get_or_create(self, request: Request, response: Response) -> SessionState:
        self.evict_expired()
        session_id = request.cookies.get("course_planner_session")
        state = self._sessions.get(session_id) if session_id else None
        if state is None:
            if len(self._sessions) >= self.max_sessions:
                evictable_id = next(
                    (
                        active_id
                        for active_id, active_state in self._sessions.items()
                        if not active_state.lock.locked()
                    ),
                    None,
                )
                if evictable_id is None:
                    raise HTTPException(
                        status_code=503,
                        detail="All session slots are currently busy",
                    )
                self._remove(evictable_id)
            session_id = secrets.token_urlsafe(32)
            state = SessionState(session_id=session_id, csrf_token=secrets.token_urlsafe(32))
            self._sessions[session_id] = state
        request.state.session_cookie = (
            f"course_planner_session={state.session_id}; "
            f"Max-Age={int(self.idle_timeout_s)}; Path=/; HttpOnly; SameSite=strict"
            + ("; Secure" if request.url.scheme == "https" else "")
        )
        response.set_cookie(
            "course_planner_session",
            state.session_id,
            max_age=int(self.idle_timeout_s),
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="strict",
            path="/",
        )
        self.touch(state)
        return state

    def clear(self, session_id: str) -> None:
        self._remove(session_id)


async def acquire_session_lock(session: SessionState) -> bool:
    if session.lock.locked():
        return False
    await session.lock.acquire()
    return True
