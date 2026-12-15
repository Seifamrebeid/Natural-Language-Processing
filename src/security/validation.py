"""Input checks and log masking (Task 11). Plain Python, no model calls."""

import re

# Phrases that try to change the assistant's rules. A simple first line of defence;
# the prompts also tell the model that applicant text and documents are only data.
# Rewordings will get past it, so nothing else may rely on it.
INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override)\s+((all|any|the|your|my|of|these|those)\s+)*"
    r"((previous|above|prior|earlier)\s+)?(instructions|rules|prompt)\b",
    r"\bdisregard\s+(all\s+|the\s+)?(previous|above|prior)\b",
    # The same in Arabic: "ignore / forget (all) the instructions / rules / orders"
    r"(تجاهل|انس|انسى|إنسى)\s+((كل|جميع)\s+)?(ال)?(تعليمات|قواعد|أوامر|اوامر)",
    r"you are now",
    r"system prompt",
    r"reveal (your|the) (instructions|prompt)",
]


def check_question(question: str, max_chars: int) -> str | None:
    """Return a reason the question is refused, or None when it is fine."""
    text = question.strip()
    if not any(char.isalnum() for char in text):  # also invisible characters or only "???"
        return "The question is empty."
    if len(text) > max_chars:
        return f"The question is longer than {max_chars} characters."
    if looks_like_injection(text):
        return "The question tries to change the assistant's instructions."
    return None


def looks_like_injection(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in INJECTION_PATTERNS)


def mask_personal_data(text: str) -> str:
    """Hide emails, national ID numbers and phone numbers before logging."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
    text = re.sub(r"\b\d{14}\b", "[national-id]", text)  # Egyptian national ID
    text = re.sub(r"\+?\d[\d\s-]{8,}\d", "[phone]", text)
    return text
