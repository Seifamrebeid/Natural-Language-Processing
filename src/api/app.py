"""FastAPI service in front of the graph, for the React interface (Task 13, decision D17).

    uvicorn src.api.app:app --port 8000

Endpoints (DOCS/architecture/ARCHITECTURE.md, section 9):

    POST /api/questions                          applicant asks          -> run()
    GET  /api/questions/{thread_id}              applicant reads result  -> get_result(applicant)
    POST /api/questions/{thread_id}/clarification applicant replies      -> answer_clarification()
    GET  /api/reviews                            reviewer lists waiting  -> get_result(reviewer)
    POST /api/reviews/{thread_id}/decision       reviewer acts           -> resume()

Security rules (DOCS/security/CHECKLIST.md):
- The server creates every thread_id (a random UUID) and sets the role itself.
  A `user_role` or `reviewer_role` in a request body is ignored.
- Reviewer endpoints need the X-Reviewer-Key header to equal REVIEWER_API_KEY.
  With no key configured they refuse every request. The key is one shared
  secret, not a login.
- Browsers may call the API only from API_ALLOWED_ORIGINS (CORS). CORS does not
  stop other programs, which is why reviewer endpoints also need the key.
- Question and reply text is never logged here.
"""

import secrets
import threading
import uuid
from collections.abc import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.config import Settings, load_settings
from src.graph import workflow
from src.human_loop.review import ReviewError
from src.schemas import GraphResult, ReviewAction, ReviewDecision, UserRole, WorkflowStatus


class QuestionIn(BaseModel):
    question: str


class ClarificationIn(BaseModel):
    reply: str


class DecisionIn(BaseModel):
    action: ReviewAction
    edited_answer: str | None = None  # needed for "edit"
    clarification_question: str | None = None  # needed for "clarify"
    note: str | None = None


class WaitingThreads:
    """The threads waiting for a reviewer, kept in server memory.

    Like the paused runs themselves (decision D10), the list is lost when the
    server restarts.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ids: dict[str, None] = {}  # a dict keeps the order the runs paused in

    def update(self, result: GraphResult) -> None:
        with self._lock:
            if result["status"] == WorkflowStatus.AWAITING_REVIEW:
                self._ids[result["thread_id"]] = None
            else:
                self._ids.pop(result["thread_id"], None)

    def ids(self) -> list[str]:
        with self._lock:
            return list(self._ids)


def create_app(settings: Settings | None = None, graph=None) -> FastAPI:
    """Build the API. Tests pass a graph built with stand-in model and retriever."""
    settings = settings or load_settings()
    # The shared graph is built on the first request, not at import, so the
    # server starts even before Ollama is running.
    get_graph: Callable = (lambda: graph) if graph is not None else workflow.get_graph
    waiting = WaitingThreads()

    app = FastAPI(title="AASTMT Admissions Assistant API (student project)")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.api_allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Reviewer-Key"],
    )

    def require_reviewer(x_reviewer_key: str | None = Header(default=None)) -> None:
        if not settings.reviewer_api_key:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Reviewer access is not configured on this server.")
        given = (x_reviewer_key or "").encode()
        if not secrets.compare_digest(given, settings.reviewer_api_key.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or wrong reviewer key.")

    @app.post("/api/questions")
    def ask(body: QuestionIn) -> dict:
        request = {"question": body.question, "thread_id": str(uuid.uuid4()), "user_role": UserRole.APPLICANT}
        result = workflow.run(request, graph=get_graph())
        waiting.update(result)
        return result

    @app.get("/api/questions/{thread_id}")
    def read_question(thread_id: str) -> dict:
        try:
            return workflow.get_result(thread_id, UserRole.APPLICANT, graph=get_graph())
        except ReviewError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error

    @app.post("/api/questions/{thread_id}/clarification")
    def clarify(thread_id: str, body: ClarificationIn) -> dict:
        try:
            result = workflow.answer_clarification(thread_id, body.reply, graph=get_graph(), settings=settings)
        except ReviewError as error:
            # The reply is refused, or the thread is not waiting for one; the run stays paused.
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        waiting.update(result)
        return result

    @app.get("/api/reviews", dependencies=[Depends(require_reviewer)])
    def list_reviews() -> list[dict]:
        results = []
        for thread_id in waiting.ids():
            try:
                results.append(workflow.get_result(thread_id, UserRole.REVIEWER, graph=get_graph()))
            except ReviewError:
                continue  # cannot happen while the graph lives, but never fail the whole list
        return results

    @app.post("/api/reviews/{thread_id}/decision", dependencies=[Depends(require_reviewer)])
    def decide(thread_id: str, body: DecisionIn) -> dict:
        decision = ReviewDecision(action=body.action, reviewer_role=UserRole.REVIEWER)
        for name in ("edited_answer", "clarification_question", "note"):
            if (value := getattr(body, name)) is not None:
                decision[name] = value
        try:
            result = workflow.resume(thread_id, decision, graph=get_graph())
        except ReviewError as error:
            # Not waiting for a reviewer, or the decision is not allowed; the run stays paused.
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        waiting.update(result)
        return result

    return app


app = create_app()
