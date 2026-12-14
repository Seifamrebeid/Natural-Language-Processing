"""The one shared model client (Task 11). Every node that calls a model uses it.

    llm = get_llm()
    text = ask(llm, system_prompt, user_text)
    data = ask_json(llm, system_prompt, user_text)
"""

import json
import re

import httpx
import ollama
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from src.config import Settings, load_settings


class LLMError(RuntimeError):
    """The model cannot be reached or gave an unusable reply; the message says what to do."""


def get_llm(settings: Settings | None = None) -> BaseChatModel:
    settings = settings or load_settings()
    # reasoning=False turns off qwen3's long "thinking" output.
    return ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        reasoning=False,
        # Ollama's default (4096) is too small for several fee tables, and it cuts
        # an over-long prompt without any error.
        num_ctx=settings.llm_context_tokens,
    )


def ask(llm: BaseChatModel, system: str, user: str) -> str:
    """Send one system prompt and one user message; return the reply text.

    Applicant text and documents always go in `user`, never in `system`.
    """
    try:
        reply = llm.invoke([SystemMessage(system), HumanMessage(user)])
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
        raise LLMError(
            f"Cannot use the language model. Start Ollama and run: "
            f"ollama pull {load_settings().llm_model} ({error})"
        ) from error
    text = str(reply.content)
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def ask_json(llm: BaseChatModel, system: str, user: str) -> dict:
    """Like ask(), but the reply must contain one JSON object."""
    text = ask(llm, system, user)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise LLMError(f"The model did not return JSON: {text[:200]}")
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise LLMError(f"The model returned invalid JSON: {text[:200]}") from error
