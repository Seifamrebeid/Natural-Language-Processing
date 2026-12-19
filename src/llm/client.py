"""The one shared model client (Task 11). Every node that calls a model uses it.

LLM_PROVIDER picks a local Ollama model (default) or Google Gemini. With Gemini,
the question and the retrieved text are sent to Google.

    llm = get_llm()
    text = ask(llm, system_prompt, user_text)
    data = ask_json(llm, system_prompt, user_text)
"""

import json
import logging
import os
import re
import threading
from functools import cache

import httpx
import ollama
from google.genai.errors import APIError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_genai.chat_models import ChatGoogleGenerativeAIError
from langchain_ollama import ChatOllama

from src.config import Settings, load_settings
from src.llm.rate_limit import PerMinuteLimiter


logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """The model cannot be reached or gave an unusable reply; the message says what to do."""


@cache
def _limiter(requests_per_minute: int) -> PerMinuteLimiter:
    """One limiter per limit, shared by every client in this process."""
    return PerMinuteLimiter(requests_per_minute)


def get_llm(settings: Settings | None = None) -> BaseChatModel:
    settings = settings or load_settings()
    if settings.llm_provider == "gemini":
        if not os.getenv("GOOGLE_API_KEY"):
            raise LLMError("LLM_PROVIDER is gemini: put GOOGLE_API_KEY in your .env file")
        # Retries wait and try again when the free tier's rate limit is reached.
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            max_retries=6,
            rate_limiter=_limiter(settings.gemini_requests_per_minute),
        )
    # reasoning=False turns off qwen3's long "thinking" output.
    return ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        reasoning=False,
        # Ollama's default (4096) is too small for several fee tables, and it cuts
        # an over-long prompt without any error.
        num_ctx=settings.llm_context_tokens,
        keep_alive=settings.ollama_keep_alive,
    )


_warming = threading.Lock()


def warm_up(settings: Settings | None = None) -> bool:
    """Load the local chat and embedding models in a background thread.

    Ollama loads a model on its first call, which takes several seconds for
    qwen3:8b. Loading it early makes the first answer as quick as the next ones.
    Both are loaded even when Gemini is the default: retrieval always embeds with
    Ollama, and the local model can still be chosen in the chat. Returns False when
    a warm-up is already running. A failure is only logged: the question itself
    reports it properly.
    """
    settings = settings or load_settings()
    if not _warming.acquire(blocking=False):
        return False

    def load() -> None:
        try:
            client = ollama.Client(host=settings.ollama_base_url)
            # An empty prompt loads the model without generating anything. The context size
            # must match get_llm(): Ollama reloads a model whose num_ctx changes, so a
            # warm-up with the default size would cause a reload instead of saving one.
            client.generate(
                model=settings.llm_model, prompt="", keep_alive=settings.ollama_keep_alive,
                options={"num_ctx": settings.llm_context_tokens},
            )
            client.embed(model=settings.embedding_model, input="warm up", keep_alive=settings.ollama_keep_alive)
        except Exception as error:  # noqa: BLE001 - logged; the next question reports it to the user
            logger.warning("Could not warm up the Ollama models: %s", error)
        finally:
            _warming.release()

    threading.Thread(target=load, name="ollama-warm-up", daemon=True).start()
    return True


def ask(llm: BaseChatModel, system: str, user: str) -> str:
    """Send one system prompt and one user message; return the reply text.

    Applicant text and documents always go in `user`, never in `system`.
    """
    try:
        reply = llm.invoke([SystemMessage(system), HumanMessage(user)])
    except (APIError, ChatGoogleGenerativeAIError) as error:
        raise LLMError(
            f"Gemini refused the request. Check GOOGLE_API_KEY, GEMINI_MODEL and "
            f"your free limit in Google AI Studio ({str(error)[:300]})"
        ) from error
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
        raise LLMError(
            f"Cannot use the language model. Start Ollama and run: "
            f"ollama pull {load_settings().llm_model} ({error})"
        ) from error
    text = str(reply.text)  # Gemini returns a list of blocks; .text joins them
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if not text:
        raise LLMError("The model returned an empty reply. Please try again.")
    return text


def ask_json(llm: BaseChatModel, system: str, user: str) -> dict:
    """Like ask(), but the reply must contain one JSON object."""
    text = ask(llm, system, user)
    start = text.find("{")
    if start < 0:
        raise LLMError(f"The model did not return JSON: {text[:200]}")
    try:
        reply, end = json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError as error:
        raise LLMError(f"The model returned invalid JSON: {text[:200]}") from error
    # The local model sometimes adds an extra "}" after a good reply, which is harmless.
    # A second object is not: it is unclear which of the two is meant.
    if "{" in text[end:]:
        raise LLMError(f"The model returned more than one JSON object: {text[:200]}")
    return reply
