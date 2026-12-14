"""Central settings, read from environment variables (see .env.example)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    llm_model: str
    llm_provider: str
    gemini_model: str
    gemini_requests_per_minute: int
    llm_context_tokens: int
    embedding_model: str
    knowledge_base_dir: Path
    vector_store_dir: Path
    sample_queries_path: Path
    chunk_size: int
    chunk_overlap: int
    top_k: int
    retrieval_min_score: float
    quality_threshold: float
    max_retries: int
    max_query_chars: int
    # HTTP API (Task 13, decision D17). An empty key makes every reviewer request fail.
    # repr=False keeps the key out of any printed or logged Settings.
    reviewer_api_key: str = field(default="", repr=False)
    api_allowed_origins: tuple[str, ...] = ("http://localhost:5173",)
    # Applicant accounts and saved chat history (decision D18, proposed).
    accounts_db_path: Path = PROJECT_ROOT / "data" / "accounts.sqlite3"
    session_days: int = 7
    session_cookie_secure: bool = False  # set true when the API is served over HTTPS

    def __post_init__(self) -> None:
        if self.chunk_size <= 0 or not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be at least 0 and smaller than CHUNK_SIZE")
        if self.top_k < 1 or self.max_query_chars < 1:
            raise ValueError("TOP_K and MAX_QUERY_CHARS must be at least 1")
        if self.llm_provider not in ("ollama", "gemini"):
            raise ValueError("LLM_PROVIDER must be ollama or gemini")
        if self.gemini_requests_per_minute < 1:
            raise ValueError("GEMINI_REQUESTS_PER_MINUTE must be at least 1")
        if self.llm_context_tokens < 1:
            raise ValueError("LLM_CONTEXT_TOKENS must be at least 1")
        if not 0 <= self.retrieval_min_score <= 1:
            raise ValueError("RETRIEVAL_MIN_SCORE must be between 0 and 1")
        if not 0 <= self.quality_threshold <= 1:
            raise ValueError("QUALITY_THRESHOLD must be between 0 and 1")
        if self.max_retries < 0:
            raise ValueError("MAX_RETRIES cannot be negative")
        if self.session_days < 1:
            raise ValueError("SESSION_DAYS must be at least 1")
        if "*" in self.api_allowed_origins:
            raise ValueError("API_ALLOWED_ORIGINS must list origins; '*' would let any website call the API")


def load_settings() -> Settings:
    """Build settings from the environment; real variables override the .env file."""
    load_dotenv(PROJECT_ROOT / ".env")
    return Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        llm_model=os.getenv("LLM_MODEL", "qwen3:8b"),
        llm_provider=os.getenv("LLM_PROVIDER", "ollama").strip().lower(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        gemini_requests_per_minute=int(os.getenv("GEMINI_REQUESTS_PER_MINUTE", "14")),
        llm_context_tokens=int(os.getenv("LLM_CONTEXT_TOKENS", "8192")),
        embedding_model=os.getenv("EMBEDDING_MODEL", "nomic-embed-text"),
        knowledge_base_dir=PROJECT_ROOT / os.getenv("KNOWLEDGE_BASE_DIR", "data/knowledge_base"),
        vector_store_dir=PROJECT_ROOT / os.getenv("VECTOR_STORE_DIR", "vectorstore"),
        sample_queries_path=PROJECT_ROOT
        / os.getenv("SAMPLE_QUERIES_PATH", "data/sample_queries.json"),
        chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "150")),
        top_k=int(os.getenv("TOP_K", "4")),
        retrieval_min_score=float(os.getenv("RETRIEVAL_MIN_SCORE", "0.62")),
        quality_threshold=float(os.getenv("QUALITY_THRESHOLD", "0.7")),
        max_retries=int(os.getenv("MAX_RETRIES", "2")),
        max_query_chars=int(os.getenv("MAX_QUERY_CHARS", "1000")),
        reviewer_api_key=os.getenv("REVIEWER_API_KEY", "").strip(),
        api_allowed_origins=tuple(
            origin.strip()
            for origin in os.getenv("API_ALLOWED_ORIGINS", "http://localhost:5173").split(",")
            if origin.strip()
        ),
        accounts_db_path=PROJECT_ROOT / os.getenv("ACCOUNTS_DB_PATH", "data/accounts.sqlite3"),
        session_days=int(os.getenv("SESSION_DAYS", "7")),
        session_cookie_secure=os.getenv("SESSION_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
    )
