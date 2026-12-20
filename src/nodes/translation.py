"""Arabic support (decision D19).

The graph, its documents and its code checks (fee tables, score categories,
deadlines) all work in English. So an Arabic question is translated to English
first, runs through the same graph as an English one, and the answer is
translated back to Arabic at the end.

A translation must not change a fee, a score or a date. Every translation is
checked: it must hold exactly the same numbers as the text it came from, and it
must be in the right language. One retry is allowed. If it still fails, an
Arabic question is refused politely (nothing is guessed), and an answer stays in
English with a warning that says so.
"""

import re
import time
from collections import Counter

from langchain_core.language_models import BaseChatModel

from src.llm.client import ask
from src.prompts import templates
from src.schemas import GraphState, Language, Node, Step, WorkflowStatus
from src.security.validation import looks_like_injection

# Arabic-Indic and Persian digits become 0-9, so "٣٠٠" and "300" count as the same number.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_THOUSANDS = re.compile(r"(?<=\d)[,٬](?=\d{3}(?!\d))")
_ATTEMPTS = 2
_URL = re.compile(r"(?:https?://|www\.)\S+")

# Campuses named in the documents: English name -> how it is written in Arabic.
# A reply that names the wrong campus is as bad as one with the wrong fee, so a
# translation must name the same campuses as the text it came from.
_PLACES = {
    "alamein": ("العلمين",),
    "smart village": ("القرية الذكية",),
    "sheraton": ("شيراتون",),
    "aswan": ("أسوان", "اسوان"),
    "cairo": ("القاهرة", "القاهره"),
    "south valley": ("جنوب الوادي",),
    "alexandria": ("الإسكندرية", "الاسكندرية", "إسكندرية"),
    "port said": ("بورسعيد", "بور سعيد"),
    "latakia": ("اللاذقية",),
    "abu qir": ("أبو قير", "ابو قير"),
    "miami": ("ميامي",),
}


def _places_in_english(text: str) -> set[str]:
    return {place for place in _PLACES if place in text.lower()}


def _places_in_arabic(text: str) -> set[str]:
    lowered = text.lower()
    return {place for place, forms in _PLACES.items() if place in lowered or any(form in text for form in forms)}


def numbers_in(text: str) -> Counter:
    """Every number in the text, as a count, so a changed, lost or added number is noticed."""
    text = _THOUSANDS.sub("", text.translate(_DIGITS))
    return Counter(re.findall(r"\d+", text))


def arabic_share(text: str) -> float:
    """The share of letters that are Arabic (0 for a text without letters)."""
    letters = [char for char in _URL.sub(" ", text) if char.isalpha()]
    if not letters:
        return 0.0
    return sum("؀" <= char <= "ۿ" or "ݐ" <= char <= "ݿ" for char in letters) / len(letters)


def is_arabic(text: str) -> bool:
    return arabic_share(text) >= 0.25  # names, acronyms and codes such as ABET or USD stay in Latin letters


def to_english(llm: BaseChatModel, text: str) -> str | None:
    """The English translation of an Arabic question, or None if it cannot be trusted."""
    for _ in range(_ATTEMPTS):
        reply = " ".join(ask(llm, templates.TRANSLATE_TO_EN, templates.data_block("question", text)).split())
        if reply and arabic_share(reply) < 0.2 and numbers_in(reply) == numbers_in(text):
            if _places_in_english(reply) == _places_in_arabic(text):
                return reply
    return None


def to_arabic(llm: BaseChatModel, text: str) -> str | None:
    """The Arabic translation of a reply, or None if it cannot be trusted.

    Text that is already Arabic (a staff member may write Arabic) is returned unchanged.
    """
    if not text.strip() or is_arabic(text):
        return text
    for _ in range(_ATTEMPTS):
        reply = ask(llm, templates.TRANSLATE_TO_AR, templates.data_block("answer", text)).strip()
        if reply and is_arabic(reply) and numbers_in(reply) == numbers_in(text):
            if _places_in_arabic(reply) == _places_in_arabic(text):
                return reply
    return None


def localize(llm: BaseChatModel, answer: str, warnings: list[str]) -> tuple[str, list[str]]:
    """The answer and its warnings in Arabic. Whatever cannot be translated stays English, with a warning."""
    translated = to_arabic(llm, answer)
    failed = translated is None
    kept_warnings = []
    for warning in warnings:
        local = to_arabic(llm, warning)
        failed = failed or local is None
        kept_warnings.append(warning if local is None else local)
    if failed:
        kept_warnings.append(templates.TRANSLATION_FAILED_WARNING)
    return (answer if translated is None else translated), kept_warnings


def _step(summary: str, started: float) -> list[Step]:
    return [Step(node=Node.TRANSLATE_INPUT, summary=summary, duration_ms=round((time.perf_counter() - started) * 1000, 1))]


def translate_input(state: GraphState, llm: BaseChatModel) -> dict:
    """Make the Arabic question English. `question` becomes the translation and
    `original_question` keeps the applicant's words, which staff also see."""
    started = time.perf_counter()
    original = state["question"]
    english = to_english(llm, original)
    problem = None
    if english is None:
        problem = "The question could not be translated reliably."
    elif looks_like_injection(english):
        problem = "The question tries to change the assistant's instructions."  # the Arabic check can miss it
    if problem:
        return {
            "status": WorkflowStatus.INVALID_INPUT,
            "error": problem,
            "original_question": original,
            "history": _step(f"refused: {problem}", started),
        }
    return {
        "question": english,
        "original_question": original,
        "history": _step(f"ar -> en: {english[:80]}", started),
    }


def arabic(state: GraphState) -> bool:
    return state.get("language") == Language.ARABIC
