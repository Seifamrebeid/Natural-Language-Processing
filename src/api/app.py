"""FastAPI service in front of the graph, for the React interface (Task 13, decision D17).

    uvicorn src.api.app:app --port 8000

Endpoints (DOCS/architecture/ARCHITECTURE.md, section 9):

    GET    /api/providers                           which models can answer
    POST   /api/questions                           applicant asks          -> run()
                                                    (with "history", a follow-up is completed first: D21)
    POST   /api/questions/stream                    the same, with live steps -> run_stream()
    POST   /api/warmup                              load the local models before the first question
    GET    /api/voice                               what speech this server offers
    POST   /api/voice/transcribe?hint=ar&partial=0  16 kHz WAV -> {"text", "language"} (Whisper)
    POST   /api/voice/speak                         {"text", "language"} -> WAV (Piper)
    GET    /api/questions/{thread_id}               applicant reads result  -> get_result(applicant)
    POST   /api/questions/{thread_id}/clarification applicant replies       -> answer_clarification()
    GET    /api/reviews                             reviewer lists waiting  -> get_result(reviewer)
    POST   /api/reviews/{thread_id}/decision        reviewer acts           -> resume()
    POST   /api/auth/register | login | logout      applicant accounts (D18, proposed)
    GET    /api/auth/me                             who is signed in
    GET    /api/history, DELETE /api/history        saved chat of the signed-in applicant

Model choice: a question may name a provider ("ollama" or "gemini"). The server
keeps one compiled graph per provider and remembers which one each thread
used, because a paused run lives in its graph's checkpointer and must be
resumed there. Gemini is offered only when GOOGLE_API_KEY is set; it sends the
question and retrieved text to Google.

Accounts are optional: guests chat as before. For a signed-in applicant, each
question and the applicant's view of its reply are saved (src/api/accounts.py),
and the saved reply is updated when staff decide.

Security rules (DOCS/security/CHECKLIST.md):
- The server creates every thread_id (a random UUID) and sets the role itself.
  A `user_role` or `reviewer_role` in a request body is ignored.
- Reviewer endpoints need the X-Reviewer-Key header to equal REVIEWER_API_KEY.
  With no key configured they refuse every request. The key is one shared
  secret, not a login.
- Browsers may call the API only from API_ALLOWED_ORIGINS (CORS). CORS does not
  stop other programs, which is why reviewer endpoints also need the key.
- The applicant session is an HttpOnly, SameSite=Lax cookie, so page scripts
  cannot read it and other sites' requests do not carry it.
- Question, reply and password text is never logged here.
"""

import json
import logging
import os
import secrets
import threading
import uuid
from dataclasses import replace
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from src.api.accounts import AccountError, AccountStore
from src.config import Settings, load_settings
from src import follow_up
from src.graph import workflow
from src.human_loop.review import ReviewError
from src.llm.client import LLMError, get_llm, warm_up
from src.speech import LANGUAGES, Speech, SpeechError
from src.schemas import GraphResult, ReviewAction, ReviewDecision, UserRole, WorkflowStatus

logger = logging.getLogger(__name__)

Provider = Literal["ollama", "gemini"]
PROVIDERS: tuple[Provider, ...] = ("ollama", "gemini")
SESSION_COOKIE = "aa_session"
WAITING = (WorkflowStatus.AWAITING_REVIEW, WorkflowStatus.AWAITING_APPLICANT)

User = tuple[int, str] | None  # (id, username), or None for a guest

# A request over these sizes is refused before anything is stored or hashed. The
# question limit the applicant sees is MAX_QUERY_CHARS, checked by the graph.
MAX_TEXT = 20_000
MAX_CREDENTIAL = 200
MAX_AUDIO_BYTES = 4_000_000  # about two minutes of 16 kHz WAV; the chat stops recording at one
MAX_SPOKEN_TEXT = 4_000
MAX_HISTORY = 10  # exchanges a question may carry; follow_up uses the last few


class TurnIn(BaseModel):
    """One earlier exchange the chat shows, for follow-up questions (D21)."""

    question: str = Field(max_length=MAX_TEXT)
    answer: str = Field(max_length=MAX_TEXT)


class QuestionIn(BaseModel):
    question: str = Field(max_length=MAX_TEXT)
    provider: Provider | None = None  # None: the server's LLM_PROVIDER
    history: list[TurnIn] = Field(default_factory=list, max_length=MAX_HISTORY)  # oldest first


class SpeakIn(BaseModel):
    text: str = Field(max_length=MAX_SPOKEN_TEXT)
    language: Literal["ar", "en"]


class ClarificationIn(BaseModel):
    reply: str = Field(max_length=MAX_TEXT)


class DecisionIn(BaseModel):
    action: ReviewAction
    edited_answer: str | None = Field(default=None, max_length=MAX_TEXT)  # needed for "edit"
    clarification_question: str | None = Field(default=None, max_length=MAX_TEXT)  # needed for "clarify"
    note: str | None = Field(default=None, max_length=MAX_TEXT)


class CredentialsIn(BaseModel):
    username: str = Field(max_length=MAX_CREDENTIAL)
    password: str = Field(max_length=MAX_CREDENTIAL)


class Threads:
    """Which provider each thread used, and which threads wait for a reviewer.

    Kept in server memory: like the paused runs themselves (decision D10), it is
    lost when the server restarts.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._provider: dict[str, str] = {}
        self._waiting: dict[str, None] = {}  # a dict keeps the order the runs paused in

    def provider(self, thread_id: str) -> str | None:
        with self._lock:
            return self._provider.get(thread_id)

    def update(self, result: GraphResult, provider: str) -> None:
        with self._lock:
            self._provider[result["thread_id"]] = provider
            if result["status"] == WorkflowStatus.AWAITING_REVIEW:
                self._waiting[result["thread_id"]] = None
            else:
                self._waiting.pop(result["thread_id"], None)

    def waiting(self) -> list[str]:
        with self._lock:
            return list(self._waiting)


def available_providers() -> list[str]:
    """Ollama always; Gemini only when its key is configured."""
    return [p for p in PROVIDERS if p == "ollama" or os.getenv("GOOGLE_API_KEY")]


def create_app(
    settings: Settings | None = None,
    graph=None,
    graphs: dict | None = None,
    accounts: AccountStore | None = None,
    speech: Speech | None = None,
    follow_up_llm=None,
) -> FastAPI:
    """Build the API.

    Tests pass `graph` (one stand-in graph for every provider) or `graphs` (one
    per provider), an `accounts` store in a temporary folder, and a stand-in
    `follow_up_llm` that rewrites follow-up questions (src/follow_up.py). Otherwise each
    provider's graph is built on first use, so the server starts even before
    Ollama is running.
    """
    settings = settings or load_settings()
    accounts = accounts or AccountStore(settings.accounts_db_path, settings.session_days)
    speech = speech or Speech(settings)
    built: dict[str, object] = dict(graphs or {})
    build_lock = threading.Lock()
    threads = Threads()

    def graph_for(provider: str):
        if graph is not None:
            return graph
        with build_lock:
            if provider not in built:
                built[provider] = workflow.build_graph(settings=replace(settings, llm_provider=provider))
            return built[provider]

    def thread_provider(thread_id: str) -> str:
        return threads.provider(thread_id) or settings.llm_provider

    def respond(result: GraphResult, provider: str) -> dict:
        threads.update(result, provider)
        return {**result, "provider": provider}

    def applicant_view(thread_id: str, provider: str) -> dict:
        result = workflow.get_result(thread_id, UserRole.APPLICANT, graph=graph_for(provider))
        return {**result, "provider": provider}

    app = FastAPI(title="AASTMT Admissions Assistant API (student project)")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.api_allowed_origins),
        allow_credentials=True,  # the session cookie
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Reviewer-Key"],
    )

    def require_reviewer(x_reviewer_key: str | None = Header(default=None)) -> None:
        if not settings.reviewer_api_key:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Reviewer access is not configured on this server.")
        given = (x_reviewer_key or "").encode()
        if not secrets.compare_digest(given, settings.reviewer_api_key.encode()):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or wrong reviewer key.")

    def current_user(aa_session: str | None = Cookie(default=None)) -> User:
        return accounts.user_for_token(aa_session)

    def require_user(user: User = Depends(current_user)) -> tuple[int, str]:
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")
        return user

    def start_session(response: Response, user_id: int) -> None:
        response.set_cookie(
            SESSION_COOKIE,
            accounts.create_session(user_id),
            max_age=settings.session_days * 86400,
            httponly=True,
            samesite="lax",
            secure=settings.session_cookie_secure,
            path="/api",
        )

    # --- Models -----------------------------------------------------------------

    @app.get("/api/providers")
    def providers() -> dict:
        return {
            "default": settings.llm_provider,
            "available": available_providers(),
            "models": {"ollama": settings.llm_model, "gemini": settings.gemini_model},
        }

    @app.post("/api/warmup")
    def warmup() -> dict:
        """Load the local models in the background, so the first question does not wait.

        The chat calls this when it opens and when voice chat starts. It only loads
        the configured models; nothing the applicant wrote is sent.
        """
        speech.warm_up()
        return {"started": warm_up(settings)}

    # --- Voice (src/speech.py) -----------------------------------------------------------

    @app.get("/api/voice")
    def voice_status() -> dict:
        """What the chat can offer: the microphone needs `transcribe`; `voices` read answers aloud."""
        return {"transcribe": speech.can_transcribe(), "voices": speech.voices()}

    @app.post("/api/voice/transcribe")
    async def transcribe(request: Request, hint: Literal["ar", "en"] = "ar", partial: bool = False) -> dict:
        """The text of a recording. Called repeatedly while the applicant speaks (partial=true),
        so the words appear in the message box, and once more when they stop.
        The audio and its text are not stored or logged."""
        data = await request.body()
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The recording is too long.")
        if not speech.can_transcribe():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Speech to text is not installed on this server.")
        try:
            transcript = await run_in_threadpool(speech.transcribe, data, hint, partial)
        except SpeechError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
        return {"text": transcript.text, "language": transcript.language}

    @app.post("/api/voice/speak")
    async def speak(body: SpeakIn) -> Response:
        if body.language not in LANGUAGES or not body.text.strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nothing to read aloud.")
        try:
            audio = await run_in_threadpool(speech.synthesize, body.text, body.language)
        except SpeechError as error:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
        return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # --- Applicant -------------------------------------------------------------------

    def chosen_provider(body: QuestionIn) -> str:
        provider = body.provider or settings.llm_provider
        if provider not in available_providers():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, f"{provider} is not available on this server (no GOOGLE_API_KEY)."
            )
        return provider

    condensers: dict[str, object] = {}

    def condenser(provider: str):
        """The model that completes follow-up questions; the graph has its own."""
        if follow_up_llm is not None:
            return follow_up_llm
        with build_lock:
            if provider not in condensers:
                condensers[provider] = get_llm(replace(settings, llm_provider=provider))
            return condensers[provider]

    def new_request(body: QuestionIn, provider: str) -> dict:
        """The graph's input. A follow-up is first written as a complete question (D21)."""
        question = body.question
        if body.history:
            history = [follow_up.Turn(question=t.question, answer=t.answer) for t in body.history]
            try:
                question = follow_up.standalone_question(condenser(provider), body.question, history)
            except LLMError as error:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
        return {"question": question, "thread_id": str(uuid.uuid4()), "user_role": UserRole.APPLICANT}

    def with_asked(response: dict, body: QuestionIn) -> dict:
        """`asked` is what the applicant typed, when the graph answered a completed version of it."""
        return {**response, "asked": body.question} if response["question"] != body.question else response

    def save_question(user: User, question: str, response: dict) -> None:
        if user:
            accounts.add_message(user[0], response["thread_id"], "user", text=question)
            accounts.add_message(user[0], response["thread_id"], "assistant", result=response)

    @app.post("/api/questions")
    def ask(body: QuestionIn, user: User = Depends(current_user)) -> dict:
        provider = chosen_provider(body)
        response = with_asked(respond(workflow.run(new_request(body, provider), graph=graph_for(provider)), provider), body)
        save_question(user, body.question, response)
        return response

    @app.post("/api/questions/stream")
    def ask_stream(body: QuestionIn, user: User = Depends(current_user)) -> StreamingResponse:
        """POST /api/questions with progress: one JSON object per line (NDJSON).

        {"type": "step", "step": {...}} as each node finishes, then
        {"type": "result", "result": {...}} with exactly what POST /api/questions
        returns. If the server fails part-way, the last line is
        {"type": "error", "message": "..."} instead of a result.
        """
        provider = chosen_provider(body)
        provider_graph = graph_for(provider)

        def lines():
            try:
                if body.history:
                    # Said before the follow-up is completed, which takes a second.
                    yield json.dumps({"type": "step", "step": {"node": "follow_up", "summary": "", "duration_ms": 0}}) + "\n"
                request = new_request(body, provider)
                for event in workflow.run_stream(request, graph=provider_graph):
                    if event["type"] == "result":
                        response = with_asked(respond(event["result"], provider), body)
                        save_question(user, body.question, response)
                        event = {"type": "result", "result": response}
                    yield json.dumps(event, ensure_ascii=False) + "\n"
            except HTTPException as error:  # the follow-up could not be completed
                yield json.dumps({"type": "error", "message": error.detail}) + "\n"
            except Exception:
                # The status line was already sent, so the failure is reported in the stream.
                # Model and retrieval failures never get here: the graph returns them as status "error".
                logger.exception("Streaming a question failed")
                message = "The server failed while answering. Please try again."
                yield json.dumps({"type": "error", "message": message}) + "\n"

        # no-store and no buffering, so each line reaches the browser when it is written.
        headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        return StreamingResponse(lines(), media_type="application/x-ndjson", headers=headers)

    @app.get("/api/questions/{thread_id}")
    def read_question(thread_id: str) -> dict:
        try:
            response = applicant_view(thread_id, thread_provider(thread_id))
        except ReviewError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
        accounts.update_result(thread_id, response)  # keeps a saved chat in step with staff decisions
        return response

    @app.post("/api/questions/{thread_id}/clarification")
    def clarify(thread_id: str, body: ClarificationIn, user: User = Depends(current_user)) -> dict:
        provider = thread_provider(thread_id)
        try:
            staff_question = applicant_view(thread_id, provider)["answer"]
        except ReviewError as error:
            # Waiting runs are kept in memory, so a restart loses them (D10).
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "This question is no longer on the server. Please ask it again."
            ) from error
        try:
            result = workflow.answer_clarification(
                thread_id, body.reply, graph=graph_for(provider), settings=settings
            )
        except ReviewError as error:
            # The reply is refused, or the thread is not waiting for one; the run stays paused.
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        response = respond(result, provider)
        if user:
            accounts.add_message(user[0], thread_id, "user", text=body.reply, reply_to=staff_question)
            accounts.add_message(user[0], thread_id, "assistant", result=response)
        return response

    # --- Reviewer --------------------------------------------------------------------

    @app.get("/api/reviews", dependencies=[Depends(require_reviewer)])
    def list_reviews() -> list[dict]:
        results = []
        for thread_id in threads.waiting():
            provider = thread_provider(thread_id)
            try:
                result = workflow.get_result(thread_id, UserRole.REVIEWER, graph=graph_for(provider))
            except ReviewError:
                continue  # cannot happen while the graph lives, but never fail the whole list
            results.append({**result, "provider": provider})
        return results

    @app.post("/api/reviews/{thread_id}/decision", dependencies=[Depends(require_reviewer)])
    def decide(thread_id: str, body: DecisionIn) -> dict:
        decision = ReviewDecision(action=body.action, reviewer_role=UserRole.REVIEWER)
        for name in ("edited_answer", "clarification_question", "note"):
            if (value := getattr(body, name)) is not None:
                decision[name] = value
        provider = thread_provider(thread_id)
        try:
            result = workflow.resume(thread_id, decision, graph=graph_for(provider))
        except ReviewError as error:
            # Not waiting for a reviewer, or the decision is not allowed; the run stays paused.
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        # Save the applicant's view only: the reviewer's result carries the draft.
        accounts.update_result(thread_id, applicant_view(thread_id, provider))
        return respond(result, provider)

    # --- Accounts and saved history (D18, proposed) ----------------------------------

    @app.post("/api/auth/register")
    def register(body: CredentialsIn, response: Response) -> dict:
        try:
            user_id = accounts.register(body.username, body.password)
        except AccountError as error:
            raise HTTPException(error.status, str(error)) from error
        start_session(response, user_id)
        return {"username": body.username.strip()}

    @app.post("/api/auth/login")
    def login(body: CredentialsIn, response: Response) -> dict:
        try:
            user_id, username = accounts.authenticate(body.username, body.password)
        except AccountError as error:
            raise HTTPException(error.status, str(error)) from error
        start_session(response, user_id)
        return {"username": username}

    @app.post("/api/auth/logout")
    def logout(response: Response, aa_session: str | None = Cookie(default=None)) -> dict:
        accounts.delete_session(aa_session)
        response.delete_cookie(SESSION_COOKIE, path="/api")
        return {"username": None}

    @app.get("/api/auth/me")
    def me(user: User = Depends(current_user)) -> dict:
        return {"username": user[1] if user else None}

    @app.get("/api/history")
    def history(user: tuple[int, str] = Depends(require_user)) -> list[dict]:
        items = accounts.history(user[0])
        latest = {item["thread_id"]: item for item in items if item["role"] == "assistant"}
        for item in latest.values():
            saved = item["result"]
            if not saved or saved["status"] not in WAITING:
                continue
            # A saved run that was waiting may have moved on, or been lost in a restart (D10).
            provider = saved.get("provider") or settings.llm_provider
            try:
                if provider not in available_providers():
                    raise ReviewError("provider no longer available")
                fresh = applicant_view(item["thread_id"], provider)
            except ReviewError:
                item["expired"] = True
                continue
            if fresh["status"] != saved["status"] or fresh["answer"] != saved["answer"]:
                accounts.update_result(item["thread_id"], fresh)
                item["result"] = fresh
        return items

    @app.delete("/api/history")
    def delete_history(user: tuple[int, str] = Depends(require_user)) -> dict:
        return {"deleted": accounts.delete_history(user[0])}

    return app


app = create_app()
