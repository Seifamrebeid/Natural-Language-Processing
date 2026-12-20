"""Shared contracts between the graph, its nodes, ingestion, evaluation and the UI.

Proposed in Task 3 and described in DOCS/architecture/ARCHITECTURE.md; the
reasons are in DOCS/architecture/DECISIONS.md. Change a name here only with
the team's agreement, because every module imports these values.

The module uses the standard library only, so it can be imported before
LangChain or LangGraph is installed.
"""

import operator
from enum import StrEnum
from typing import Annotated, NotRequired, TypedDict


# ---------------------------------------------------------------------------
# Names shared by the router, the graph edges and the UI
# ---------------------------------------------------------------------------


class Intent(StrEnum):
    """What the applicant wants, decided by the classify node."""

    ADMISSIONS = "admissions"  # programs, fees, discounts, requirements, ...
    CONVERSATION = "conversation"  # greetings, thanks, "what can you do?"
    OUT_OF_SCOPE = "out_of_scope"  # unrelated to AASTMT admissions
    ESCALATION = "escalation"  # complaint, exception, one person's eligibility


class Complexity(StrEnum):
    """How much evidence the question needs."""

    SIMPLE = "simple"  # one fact from one section
    MULTI_STEP = "multi_step"  # several facts or documents, e.g. score -> category -> fee


class DataSource(StrEnum):
    """Where the answer must come from."""

    KNOWLEDGE_BASE = "knowledge_base"
    NONE = "none"  # no retrieval: conversation or a safe refusal
    HUMAN = "human"  # only a staff member can answer


class Route(StrEnum):
    """The branch the graph takes after classification."""

    RETRIEVE = "retrieve"
    CONVERSE = "converse"
    OUT_OF_SCOPE = "out_of_scope"
    HUMAN_REVIEW = "human_review"


class Node(StrEnum):
    """Graph node names. The UI shows them in the step history."""

    VALIDATE_INPUT = "validate_input"
    TRANSLATE_INPUT = "translate_input"  # only for language == "ar": the question becomes English
    CLASSIFY = "classify"
    RETRIEVE = "retrieve"
    GENERATE = "generate"
    EVALUATE = "evaluate"
    REFINE_QUERY = "refine_query"
    HUMAN_REVIEW = "human_review"  # marks the run pending
    REVIEW_DECISION = "review_decision"  # pauses with interrupt() until a reviewer acts
    AWAIT_CLARIFICATION = "await_clarification"  # pauses until the applicant replies
    CONVERSE = "converse"
    OUT_OF_SCOPE_REPLY = "out_of_scope_reply"
    FINALIZE = "finalize"


class WorkflowStatus(StrEnum):
    """Overall state of one run, as the UI shows it."""

    RUNNING = "running"
    ANSWERED = "answered"  # final answer delivered without a reviewer
    AWAITING_REVIEW = "awaiting_review"  # paused by interrupt(), waiting for a reviewer
    AWAITING_APPLICANT = "awaiting_applicant"  # reviewer asked the applicant to clarify
    RESOLVED_BY_REVIEWER = "resolved_by_reviewer"  # reviewer approved or edited the answer
    DECLINED = "declined"  # reviewer rejected; the applicant gets the contact message
    INVALID_INPUT = "invalid_input"  # empty, too long, or blocked by input validation
    ERROR = "error"  # a component failed; the message is in GraphState["error"]


class ReviewStatus(StrEnum):
    """Human-in-the-loop status."""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"
    CLARIFICATION_REQUESTED = "clarification_requested"


class ReviewAction(StrEnum):
    """What a reviewer can send back to resume a paused graph."""

    APPROVE = "approve"  # deliver the draft answer as it is
    EDIT = "edit"  # deliver the reviewer's corrected or written answer
    REJECT = "reject"  # deliver the standard "contact admissions" message
    CLARIFY = "clarify"  # ask the applicant a question; their reply restarts the run from validation


class EscalationReason(StrEnum):
    """Why a question went to a human."""

    COMPLAINT = "complaint"
    EXCEPTION_REQUEST = "exception_request"
    INDIVIDUAL_ELIGIBILITY = "individual_eligibility"
    STAFF_REFERRAL = "staff_referral"  # a case escalation.md says staff must decide
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"  # retry limit reached
    NEEDS_CONFIRMATION = "needs_confirmation"  # the evidence is marked "needs confirmation"


class Language(StrEnum):
    """The language the applicant writes in and reads answers in (decision D19)."""

    ENGLISH = "en"
    ARABIC = "ar"  # the question is translated to English for the graph, and the answer back


class UserRole(StrEnum):
    """Role-based access control."""

    APPLICANT = "applicant"  # may only retrieve audience == "customer"
    REVIEWER = "reviewer"  # may also see internal documents and act on reviews


class Audience(StrEnum):
    """Front-matter `audience` value of a knowledge-base document."""

    CUSTOMER = "customer"
    INTERNAL = "internal"


# Which audiences each role may retrieve. Retrieval must filter on this.
ALLOWED_AUDIENCES: dict[UserRole, tuple[Audience, ...]] = {
    UserRole.APPLICANT: (Audience.CUSTOMER,),
    UserRole.REVIEWER: (Audience.CUSTOMER, Audience.INTERNAL),
}


# ---------------------------------------------------------------------------
# Documents and sources
# ---------------------------------------------------------------------------


class ChunkMetadata(TypedDict):
    """Metadata stored with every chunk in the vector store.

    Values are scalars (str, int, bool) because Chroma metadata cannot hold
    lists; list-like values are joined with ", ".
    """

    chunk_id: str  # f"{doc_id}:{chunk_index}", stable between re-indexing runs
    chunk_index: int  # position of the chunk inside its document
    doc_id: str  # front matter, e.g. "tuition_fees"
    title: str  # front matter
    section: str  # heading path, e.g. "Tuition Fees 2026-2027 > Other fees"
    version: str  # front matter, e.g. "2026-2027"
    source_type: str  # translation | compiled_summary | team_policy
    sources: str  # front matter list, joined: "fee_brochure_2026_2027, admission_faq"
    source_pages: str  # from the "Source: ..." lines, e.g. "Fee brochure, page 3"
    audience: str  # Audience value; the access filter uses it
    language: str  # "en"
    file_name: str  # e.g. "tuition_fees.md"
    needs_confirmation: bool  # the section is unconfirmed or outdated; see INGESTION.md


class RetrievedChunk(TypedDict):
    """One search result passed between nodes."""

    text: str
    metadata: ChunkMetadata
    score: float  # similarity from the vector store; higher is better


class SourceRef(TypedDict):
    """A citation the UI shows under the answer."""

    doc_id: str
    title: str
    section: str
    source_pages: str
    version: str
    needs_confirmation: bool


# ---------------------------------------------------------------------------
# Evaluation, review and step history
# ---------------------------------------------------------------------------


class Evaluation(TypedDict):
    """Result of the evaluate node. A reason is always recorded."""

    score: float  # 0 to 1; compared with settings.quality_threshold
    retrieval_relevant: bool  # do the chunks contain what the question asks?
    grounded: bool  # is every fact in the draft found in the chunks?
    passed: bool  # score >= threshold and grounded
    reason: str  # short explanation; refine_query uses it


class ReviewDecision(TypedDict):
    """What the UI sends to resume a graph paused in human_review."""

    action: ReviewAction
    reviewer_role: UserRole  # must be REVIEWER; the review node checks it
    note: NotRequired[str]  # reviewer comment; never shown to the applicant
    edited_answer: NotRequired[str]  # required when action == EDIT
    clarification_question: NotRequired[str]  # required when action == CLARIFY


class ReviewState(TypedDict):
    """Human-in-the-loop details kept in the state and shown by the UI."""

    status: ReviewStatus
    reason: EscalationReason | None
    allowed_actions: list[ReviewAction]
    decision: ReviewDecision | None


class Step(TypedDict):
    """One entry in the route history. Used by the UI and for latency."""

    node: Node
    summary: str  # e.g. "route=retrieve, complexity=multi_step"
    duration_ms: float


# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------


class GraphState(TypedDict):
    """The state every node reads and updates.

    Fields marked with operator.add are append-only: a node returns only the
    new items and LangGraph adds them to the list. Every other field is
    replaced by the latest value a node returns.
    """

    # Input
    question: str  # the applicant's words after validation; never overwritten (Arabic: its English translation)
    user_role: UserRole
    language: Language  # "ar": the question was translated, and the answer is translated back (D19)
    original_question: str  # the Arabic question as typed; "" when the applicant wrote English
    # Classification
    intent: Intent | None
    complexity: Complexity | None
    data_source: DataSource | None
    route: Route | None
    doc_hints: list[str]  # doc_ids the classifier expects, e.g. ["fee_categories", "tuition_fees"]
    # Retrieval and answer
    search_query: str  # starts as the question; refine_query rewrites it
    documents: list[RetrievedChunk]  # result of the latest retrieval only
    draft_answer: str
    final_answer: str
    sources: list[SourceRef]
    warnings: list[str]  # e.g. "deadline has passed", "needs confirmation"
    # Quality loop
    evaluation: Evaluation | None
    retry_count: int  # refinements done so far; stops at settings.max_retries
    refined_queries: Annotated[list[str], operator.add]
    # Human review and status
    review: ReviewState
    status: WorkflowStatus
    error: str | None
    # Trace for the UI and latency measurement
    history: Annotated[list[Step], operator.add]


# ---------------------------------------------------------------------------
# Interface between the UI and the graph
# ---------------------------------------------------------------------------


class GraphInput(TypedDict):
    """What the UI sends to start a run."""

    question: str
    thread_id: str  # one per conversation; the checkpointer stores state under it
    user_role: UserRole
    language: NotRequired[Language]  # default English


class GraphResult(TypedDict):
    """What the UI receives after a run or a resume."""

    thread_id: str
    question: str  # the applicant's question (with any clarification), so a reviewer sees what was asked
    language: Language
    original_question: str  # the Arabic text as typed; "" for English questions
    status: WorkflowStatus
    intent: Intent | None
    complexity: Complexity | None
    route: Route | None
    answer: str  # final_answer, or "" while waiting for review
    draft_answer: str  # shown to reviewers only
    sources: list[SourceRef]
    warnings: list[str]
    evaluation: Evaluation | None
    retry_count: int
    refined_queries: list[str]
    review: ReviewState
    history: list[Step]
    error: str | None


# ---------------------------------------------------------------------------
# Evaluation test cases (data/sample_queries.json and the Task 14 test set)
# ---------------------------------------------------------------------------


class EvalCase(TypedDict):
    """One labeled question. No real applicant data."""

    id: str  # e.g. "fee-007"
    question: str
    expected_intent: Intent
    expected_route: Route
    expected_complexity: Complexity
    expected_doc_ids: list[str]  # documents that hold the evidence; [] for no retrieval
    expected_facts: list[str]  # facts the answer must state, e.g. "6260 USD per semester"
    should_escalate: bool
    escalation_reason: EscalationReason | None
    split: str  # "dev" (used while tuning) or "held_out" (kept unseen until the final run)
    notes: str
