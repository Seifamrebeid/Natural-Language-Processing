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
    # How long Ollama keeps the models in memory after a call ("30m", "1h", "-1" for always).
    # Reloading qwen3:8b takes several seconds, which a voice conversation notices.
    ollama_keep_alive: str = "30m"
    # Voice (src/speech.py, optional: requirements-voice.txt). "auto" picks large-v3-turbo
    # on a GPU and small on the CPU; the device "auto" tries the GPU first.
    whisper_model: str = "auto"
    whisper_device: str = "auto"
    voices_dir: Path = PROJECT_ROOT / "voices"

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
        if self.whisper_device not in ("auto", "cuda", "cpu"):
            raise ValueError("WHISPER_DEVICE must be auto, cuda or cpu")
        if "*" in self.api_allowed_origins:
            raise ValueError("API_ALLOWED_ORIGINS must list origins; '*' would let any website call the API")


def _text(name: str, default: str) -> str:
    """An environment value; a line left empty in .env means the default."""
    return os.getenv(name, "").strip() or default


def _number(name: str, default: str, kind: type[int] | type[float]) -> int | float:
    value = _text(name, default)
    try:
        return kind(value)
    except ValueError as error:
        wanted = "a whole number" if kind is int else "a number"
        raise ValueError(f"{name} must be {wanted}, not {value!r}") from error


def load_settings() -> Settings:
    """Build settings from the environment; real variables override the .env file."""
    load_dotenv(PROJECT_ROOT / ".env")
    return Settings(
        ollama_base_url=_text("OLLAMA_BASE_URL", "http://localhost:11434"),
        llm_model=_text("LLM_MODEL", "qwen3:8b"),
        llm_provider=_text("LLM_PROVIDER", "ollama").strip().lower(),
        gemini_model=_text("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        gemini_requests_per_minute=_number("GEMINI_REQUESTS_PER_MINUTE", "14", int),
        llm_context_tokens=_number("LLM_CONTEXT_TOKENS", "8192", int),
        embedding_model=_text("EMBEDDING_MODEL", "nomic-embed-text"),
        knowledge_base_dir=PROJECT_ROOT / _text("KNOWLEDGE_BASE_DIR", "data/knowledge_base"),
        vector_store_dir=PROJECT_ROOT / _text("VECTOR_STORE_DIR", "vectorstore"),
        sample_queries_path=PROJECT_ROOT
        / _text("SAMPLE_QUERIES_PATH", "data/sample_queries.json"),
        chunk_size=_number("CHUNK_SIZE", "1000", int),
        chunk_overlap=_number("CHUNK_OVERLAP", "150", int),
        top_k=_number("TOP_K", "4", int),
        retrieval_min_score=_number("RETRIEVAL_MIN_SCORE", "0.62", float),
        quality_threshold=_number("QUALITY_THRESHOLD", "0.7", float),
        max_retries=_number("MAX_RETRIES", "2", int),
        max_query_chars=_number("MAX_QUERY_CHARS", "1000", int),
        reviewer_api_key=os.getenv("REVIEWER_API_KEY", "").strip(),
        api_allowed_origins=tuple(
            origin.strip()
            for origin in _text("API_ALLOWED_ORIGINS", "http://localhost:5173").split(",")
            if origin.strip()
        ),
        accounts_db_path=PROJECT_ROOT / _text("ACCOUNTS_DB_PATH", "data/accounts.sqlite3"),
        session_days=_number("SESSION_DAYS", "7", int),
        session_cookie_secure=_text("SESSION_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
        ollama_keep_alive=_text("OLLAMA_KEEP_ALIVE", "30m"),
        whisper_model=_text("WHISPER_MODEL", "auto"),
        whisper_device=_text("WHISPER_DEVICE", "auto").lower(),
        voices_dir=PROJECT_ROOT / _text("VOICES_DIR", "voices"),
    )
