"""Which language the applicant wrote in, and digit clean-up for Arabic text.

Plain Python, no model calls. The knowledge base, the search index and the code
checks (fee rows, categories, deadlines) all work on English text, so an Arabic
question is also given an English version for them (src/nodes/routing.py), and
the answer is written in Arabic for the applicant.
"""

import re

ENGLISH, ARABIC = "en", "ar"
LANGUAGES = (ENGLISH, ARABIC)

_ARABIC_LETTER = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")

# Arabic-Indic (٠-٩) and Persian (۰-۹) digits, and the Arabic decimal, thousands and percent signs.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬٪", "01234567890123456789.,%")


# Scripts neither Arabic nor English answers use. The local model (qwen3) sometimes
# switches to Chinese, and was seen writing Russian letters, in the middle of an Arabic
# answer; such an answer must not be shown. Greek, Cyrillic, Hebrew, Devanagari, Thai,
# then Chinese, Japanese and Korean.
_FOREIGN = re.compile(
    r"[\u0370-\u03FF\u0400-\u052F\u0590-\u05FF\u0900-\u097F\u0E00-\u0E7F"
    r"\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uF900-\uFAFF\uFF00-\uFFEF]"
)


def has_foreign_script(text: str) -> bool:
    """True when the answer contains text in a script neither Arabic nor English uses."""
    return bool(_FOREIGN.search(text))


def detect_language(text: str) -> str:
    """ARABIC when at least a third of the letters are Arabic, else ENGLISH.

    A third, not a half: Arabic questions often carry English names such as
    "IGCSE" or "Computer Science", and a clarification adds the reviewer's
    English question to the applicant's Arabic words.
    """
    arabic = len(_ARABIC_LETTER.findall(text))
    latin = len(_LATIN_LETTER.findall(text))
    if arabic and arabic * 3 >= arabic + latin:
        return ARABIC
    return ENGLISH


def western_digits(text: str) -> str:
    """Write Arabic-Indic digits as 0-9, so the code checks can read amounts and scores."""
    return text.translate(_DIGITS)


# --- Numbers said in words ---------------------------------------------------------------
# Speech recognition often writes "خمسة وسبعين في المئة" instead of "75%". The code
# checks read digits (a score decides the fee category), so spoken numbers are
# written as digits. Forms with and without hamza and tanween are accepted.

_UNITS = {
    "واحد": 1, "واحدة": 1, "اثنين": 2, "اثنان": 2, "إثنين": 2, "اتنين": 2, "ثلاثة": 3, "ثلاث": 3, "تلاتة": 3,
    "أربعة": 4, "اربعة": 4, "أربع": 4, "اربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6, "سبعة": 7, "سبع": 7,
    "ثمانية": 8, "ثماني": 8, "ثمان": 8, "تمانية": 8, "تسعة": 9, "تسع": 9,
}
_TENS = {
    "عشرين": 20, "عشرون": 20, "ثلاثين": 30, "ثلاثون": 30, "تلاتين": 30, "أربعين": 40, "اربعين": 40, "أربعون": 40,
    "اربعون": 40, "خمسين": 50, "خمسون": 50, "ستين": 60, "ستون": 60, "سبعين": 70, "سبعون": 70, "ثمانين": 80,
    "ثمانون": 80, "تمانين": 80, "تسعين": 90, "تسعون": 90,
}
_TEENS = {"عشرة": 10, "عشر": 10, "أحد عشر": 11, "احدى عشر": 11, "حداشر": 11, "اثنا عشر": 12, "اثني عشر": 12, "اتناشر": 12}
_PERCENT_WORDS = re.compile(r"\s*(?:في|ف|ب)\s*(?:ال)?(?:مئة|مائة|مية|ميه|مايه)|\s*بالمئة|\s*بالمائة|\s*بالمية|\s*percent", re.IGNORECASE)

_alternatives = lambda words: "|".join(sorted(map(re.escape, words), key=len, reverse=True))  # noqa: E731
_COMPOUND = re.compile(rf"(?<![\w])(?:و)?({_alternatives(_UNITS)})\s+و\s*({_alternatives(_TENS)})(?![\w])")
_TENS_ALONE = re.compile(rf"(?<![\w])(?:و)?({_alternatives(_TENS)})(?![\w])")
_UNIT_TEENS = re.compile(rf"(?<![\w])({_alternatives(_UNITS)})\s+(?:عشر|عشرة)(?![\w])")
_TEENS_ALONE = re.compile(rf"(?<![\w])({_alternatives(_TEENS)})(?![\w])")
_UNIT_BEFORE_PERCENT = re.compile(rf"(?<![\w])({_alternatives(_UNITS)})(?=\s*%)")
_AND_A_HALF = re.compile(r"(\d+)\s+و\s*(?:نص|نصف)(?![\w])")


def spoken_numbers_to_digits(text: str) -> str:
    """Write Arabic numbers said in words as digits, and "في المئة" after a number as %.

    "حصلت على خمسة وسبعين في المئة" -> "حصلت على 75%". Only whole numbers up to 100
    are converted: that covers scores and percentages, the numbers the checks need.
    """
    text = western_digits(text)
    text = _COMPOUND.sub(lambda m: str(_UNITS[m[1]] + _TENS[m[2]]), text)
    text = _UNIT_TEENS.sub(lambda m: str(10 + _UNITS[m[1]]), text)
    text = _TEENS_ALONE.sub(lambda m: str(_TEENS[m[1]]), text)
    text = _TENS_ALONE.sub(lambda m: str(_TENS[m[1]]), text)
    text = _AND_A_HALF.sub(r"\1.5", text)  # "82 ونص" -> 82.5
    # A percent word after a number, then numbers left in words right before a %.
    text = re.sub(r"(\d+(?:\.\d+)?)" + _PERCENT_WORDS.pattern, r"\1%", text, flags=re.IGNORECASE)
    text = _UNIT_BEFORE_PERCENT.sub(lambda m: str(_UNITS[m[1]]), text)
    return text

