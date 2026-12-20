"""Tests for voice: transcript clean-up, WAV checks and the /api/voice endpoints.

FakeSpeech and FakeWhisper are TEST STAND-INS for the Whisper and Piper models:
they check the API contract, the language fall-back and the clean-up, not how
well speech is recognised. That was checked by hand with the real models.
"""

import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.graph.workflow import build_graph
from src.language import spoken_numbers_to_digits
from src.speech import Speech, SpeechError, Transcript, choose_language, clean_transcript, read_wav
from tests.test_api import API_SETTINGS, temp_accounts
from tests.test_graph import ADMISSIONS, ScriptedLLM, chunk, fake_retriever


def wav(seconds: float = 1.0, rate: int = 16_000, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes((np.sin(np.arange(int(seconds * rate)) / 8) * 8000).astype("<i2").tobytes() * channels)
    return buffer.getvalue()


# --- Clean-up of what Whisper writes ------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "written"),
    [
        ("حصلت على خمسة وسبعين في المئة في الثانوية العامة", "حصلت على 75% في الثانوية العامة"),
        ("جبت تسعين بالمية", "جبت 90%"),
        ("حصلت على اثنين وثمانين ونص في المية", "حصلت على 82.5%"),
        ("معايا ٨٥٪", "معايا 85%"),
        ("حصلت على 75 في المئة", "حصلت على 75%"),
        ("كم رسوم التقديم؟", "كم رسوم التقديم؟"),
        ("في وقت واحد", "في وقت واحد"),  # a number word that is not a quantity stays
    ],
)
def test_spoken_numbers_become_digits(said: str, written: str) -> None:
    # The fee category is worked out in code from a score written with digits.
    assert spoken_numbers_to_digits(said) == written


def test_phrases_whisper_invents_for_silence_are_dropped() -> None:
    assert clean_transcript("ترجمة نانسي قنقر") == ""
    assert clean_transcript("Thank you for watching.") == ""
    assert clean_transcript("What is the application fee?") == "What is the application fee?"


def test_only_16_khz_mono_wav_is_accepted() -> None:
    assert read_wav(wav(0.5)).shape == (8000,)
    with pytest.raises(SpeechError):
        read_wav(wav(0.5, rate=44_100))
    with pytest.raises(SpeechError):
        read_wav(wav(0.5, channels=2))
    with pytest.raises(SpeechError):
        read_wav(b"not audio")


# --- Language: Arabic or English only ----------------------------------------------------


class FakeWhisper:
    """Test stand-in: Whisper's language probabilities are given; it transcribes in the language asked."""

    def __init__(self, probabilities: dict[str, float], confidence: dict[str, float] | None = None):
        self.probabilities = probabilities
        self.confidence = confidence or {}
        self.calls: list[dict] = []

    def detect_language(self, audio, **options):
        ranked = sorted(self.probabilities.items(), key=lambda item: -item[1])
        return ranked[0][0], ranked[0][1], ranked

    def transcribe(self, audio, **options):
        self.calls.append(options)
        text = " شكرا" if options["language"] == "ar" else " Thank you."
        confidence = self.confidence.get(options["language"], -0.3)
        return iter([SimpleNamespace(text=text, avg_logprob=confidence)]), SimpleNamespace(language=options["language"])


@pytest.mark.parametrize(
    ("probabilities", "hint", "chosen"),
    [
        ({"ar": 0.9, "en": 0.05}, "ar", "ar"),
        ({"ar": 0.9, "en": 0.05}, "en", "ar"),  # Arabic spoken in the English chat
        ({"en": 0.5, "ar": 0.4}, "en", "ar"),  # Arabic likely enough in the English chat
        ({"nl": 0.4, "en": 0.11, "ar": 0.0}, "ar", None),  # Whisper cannot tell: try both
        ({"en": 0.7, "ar": 0.2}, "ar", "ar"),  # the Arabic chat keeps Arabic unless English is clear
        ({"en": 0.97, "ar": 0.02}, "ar", "en"),  # English clearly spoken in the Arabic chat
        ({"en": 0.9, "ar": 0.05}, "en", "en"),
        ({"fa": 0.5, "ur": 0.2, "en": 0.2}, "en", "ar"),  # Egyptian Arabic heard as Persian or Urdu
        ({"ja": 0.9, "en": 0.01, "ar": 0.01}, "en", None),
    ],
)
def test_language_choice_leans_to_the_chat_language_and_to_arabic(probabilities, hint, chosen) -> None:
    assert choose_language(probabilities, hint) == chosen


def test_the_recording_is_transcribed_in_the_chosen_language_with_its_vocabulary() -> None:
    speech = Speech(API_SETTINGS)
    # What Whisper did with a short "شكرا" in the English chat: English first, Arabic close behind.
    speech._whisper = FakeWhisper({"en": 0.55, "ar": 0.4})
    result = speech.transcribe(wav(1.0), hint="en")

    assert result == Transcript("شكرا", "ar")  # not "Thank you."
    assert speech._whisper.calls[0]["language"] == "ar"
    assert "الأكاديمية" in speech._whisper.calls[0]["initial_prompt"]


def test_when_whisper_cannot_tell_both_languages_are_tried_and_the_confident_one_kept() -> None:
    speech = Speech(API_SETTINGS)
    speech._whisper = FakeWhisper({"nl": 0.4, "en": 0.11}, confidence={"ar": -0.4, "en": -0.9})
    assert speech.transcribe(wav(1.0), hint="en") == Transcript("شكرا", "ar")
    assert [call["language"] for call in speech._whisper.calls] == ["ar", "en"]

    # English wins only when clearly more confident than Arabic.
    speech._whisper = FakeWhisper({"nl": 0.4, "en": 0.11}, confidence={"ar": -0.9, "en": -0.2})
    assert speech.transcribe(wav(1.0), hint="ar") == Transcript("Thank you.", "en")


def test_a_click_shorter_than_a_quarter_second_is_silence() -> None:
    speech = Speech(API_SETTINGS)
    speech._whisper = FakeWhisper({"ar": 1.0})
    assert speech.transcribe(wav(0.1), hint="en") == Transcript("", "en")
    assert speech._whisper.calls == []


# --- The /api/voice endpoints -------------------------------------------------------------


class FakeSpeech:
    """Test stand-in for src.speech.Speech."""

    def __init__(self, transcribe: bool = True, voices: tuple[str, ...] = ("ar", "en")):
        self._transcribe, self._voices = transcribe, list(voices)
        self.calls: list[tuple] = []

    def can_transcribe(self) -> bool:
        return self._transcribe

    def voices(self) -> list[str]:
        return self._voices

    def transcribe(self, data: bytes, hint: str, partial: bool) -> Transcript:
        self.calls.append((hint, partial))
        read_wav(data)
        return Transcript("كم رسوم التقديم؟", "ar")

    def synthesize(self, text: str, language: str) -> bytes:
        if language not in self._voices:
            raise SpeechError(f"No {language} voice is installed on the server.")
        return wav(0.2)

    def warm_up(self) -> None:
        self.calls.append(("warm_up",))


def client(speech: FakeSpeech) -> TestClient:
    graph = build_graph(llm=ScriptedLLM(ADMISSIONS), retriever=fake_retriever([chunk()]), settings=API_SETTINGS)
    return TestClient(create_app(settings=API_SETTINGS, graph=graph, accounts=temp_accounts(), speech=speech))


def test_voice_status_says_what_the_chat_can_offer() -> None:
    assert client(FakeSpeech()).get("/api/voice").json() == {"transcribe": True, "voices": ["ar", "en"]}
    assert client(FakeSpeech(False, ())).get("/api/voice").json() == {"transcribe": False, "voices": []}


def test_transcribe_returns_the_text_and_passes_the_hint_and_partial_flag() -> None:
    speech = FakeSpeech()
    response = client(speech).post(
        "/api/voice/transcribe?hint=en&partial=true", content=wav(), headers={"Content-Type": "audio/wav"}
    )
    assert response.status_code == 200
    assert response.json() == {"text": "كم رسوم التقديم؟", "language": "ar"}
    assert speech.calls == [("en", True)]


def test_transcribe_refuses_bad_audio_a_long_recording_and_a_missing_model() -> None:
    assert client(FakeSpeech()).post("/api/voice/transcribe", content=b"not audio").status_code == 400
    assert client(FakeSpeech()).post("/api/voice/transcribe", content=b"0" * 4_000_001).status_code == 413
    assert client(FakeSpeech(transcribe=False)).post("/api/voice/transcribe", content=wav()).status_code == 503
    assert client(FakeSpeech()).post("/api/voice/transcribe?hint=fr", content=wav()).status_code == 422


def test_speak_returns_wav_or_says_the_voice_is_missing() -> None:
    response = client(FakeSpeech()).post("/api/voice/speak", json={"text": "رسوم التقديم 300 دولار.", "language": "ar"})
    assert response.status_code == 200 and response.headers["content-type"] == "audio/wav"
    assert response.content.startswith(b"RIFF")

    missing = client(FakeSpeech(voices=("en",))).post("/api/voice/speak", json={"text": "نص", "language": "ar"})
    assert missing.status_code == 503


def test_warmup_also_loads_speech() -> None:
    speech = FakeSpeech()
    client(speech).post("/api/warmup")
    assert ("warm_up",) in speech.calls


def test_recordings_and_transcripts_are_not_logged(caplog) -> None:
    import logging

    caplog.set_level(logging.DEBUG)
    api = client(FakeSpeech())
    assert api.post("/api/voice/transcribe?hint=ar", content=wav(1.0)).json()["text"] == "كم رسوم التقديم؟"
    assert api.post("/api/voice/speak", json={"text": "رسوم التقديم 300 USD", "language": "ar"}).status_code == 200
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "رسوم" not in logged
