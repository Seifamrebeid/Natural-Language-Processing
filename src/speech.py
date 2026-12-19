"""Speech to text (Whisper) and text to speech (Piper), both on this server.

The browser records the microphone as 16 kHz WAV and sends it here; nothing
leaves the machine. The models are optional (requirements-voice.txt): without
them the API says voice is unavailable and the chat hides the microphone.

    transcribe(wav_bytes, hint="ar") -> Transcript(text, language)
    synthesize("نص", "ar") -> WAV bytes

Whisper runs on the GPU when CUDA works (large-v3-turbo, about 0.3 s per question
on an RTX 5070) and otherwise on the CPU (small, about 2 s).
"""

import glob
import io
import re
import logging
import os
import sys
import threading
import wave
from dataclasses import dataclass

import numpy as np

from src.config import Settings, load_settings
from src.language import spoken_numbers_to_digits

logger = logging.getLogger(__name__)

LANGUAGES = ("ar", "en")
SAMPLE_RATE = 16_000  # what Whisper expects; the browser records at this rate

# Words that bias Whisper toward the admission vocabulary and the right spelling.
_VOCABULARY = {
    "ar": "الأكاديمية العربية للعلوم والتكنولوجيا والنقل البحري، المصروفات، الثانوية العامة، الفئة، رسوم التقديم، الهندسة، الحاسبات.",
    "en": "AASTMT admissions, tuition per semester, Thanaweya Amma, IGCSE, fee category, application fee, Engineering.",
}

# Piper voices, in VOICES_DIR (README: Voice setup).
_PIPER_VOICES = {"ar": "ar_JO-kareem-medium.onnx", "en": "en_US-lessac-medium.onnx"}


# Phrases Whisper writes for silence or noise, learned from video subtitles. A
# transcript that is only one of these is treated as silence.
_INVENTED = re.compile(
    r"ترجمة\s+نانسي\s+قنقر|اشتركوا?\s+في\s+القناة|شكرا\s+(?:لكم\s+)?(?:على|ل)\s*المشاهدة|"
    r"thank(?:s| you) for watching|subtitles? by|please subscribe|amara\.org",
    re.IGNORECASE,
)


def clean_transcript(text: str) -> str:
    """Drop the phrases Whisper invents for silence, and write spoken numbers as digits."""
    text = _INVENTED.sub(" ", text)
    if not any(char.isalnum() for char in text):
        return ""
    return " ".join(spoken_numbers_to_digits(text).split())


# Languages Whisper confuses with spoken Arabic, Egyptian Arabic above all: their
# probability counts for Arabic. ("mt", Maltese, is a language descended from Arabic.)
_ARABIC_LIKE = ("ar", "fa", "ur", "ps", "mt")


def choose_language(probabilities: dict[str, float], hint: str) -> str | None:
    """Arabic, English, or None when Whisper cannot tell.

    Only Arabic and English are compared. When Whisper is fairly sure (one of the
    two has at least half the probability), the chat's language wins unless the
    other is clearly more likely, leaning toward Arabic, the applicants' language:
    an Arabic chat switches to English only when English has over 90% of the two,
    an English chat switches to Arabic when Arabic has over 35%. Short words such
    as "شكرا" leave Whisper unsure (it guessed Dutch or Japanese in testing): then
    None, and the caller transcribes both ways and keeps the more confident text.
    """
    arabic = sum(probabilities.get(code, 0.0) for code in _ARABIC_LIKE)
    english = probabilities.get("en", 0.0)
    if max(arabic, english) < 0.5:
        return None
    share = arabic / (arabic + english)
    if hint == "ar":
        return "en" if share < 0.10 else "ar"
    return "ar" if share > 0.35 else "en"


# When both are tried, Arabic wins unless the English text is clearly more confident
# (average log-probability per token, higher is better).
_ARABIC_LEAN = 0.15


class SpeechError(RuntimeError):
    """Speech is not available here, or the audio cannot be used; the message says why."""


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str  # "ar" or "en"


def read_wav(data: bytes) -> np.ndarray:
    """16-bit mono WAV at 16 kHz -> float32 samples in [-1, 1]."""
    try:
        with wave.open(io.BytesIO(data)) as audio:
            if audio.getsampwidth() != 2 or audio.getnchannels() != 1 or audio.getframerate() != SAMPLE_RATE:
                raise SpeechError("Send 16-bit mono WAV recorded at 16 kHz.")
            frames = audio.readframes(audio.getnframes())
    except (wave.Error, EOFError) as error:
        raise SpeechError(f"The audio is not a valid WAV file ({error}).") from error
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def _add_cuda_libraries() -> None:
    """Let ctranslate2 find the CUDA libraries installed with pip (nvidia-cublas-cu12, nvidia-cudnn-cu12)."""
    for folder in glob.glob(os.path.join(sys.prefix, "Lib", "site-packages", "nvidia", "*", "bin")) + glob.glob(
        os.path.join(sys.prefix, "lib", "python*", "site-packages", "nvidia", "*", "lib")
    ):
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(folder)
        os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")


class Speech:
    """Loads the models on first use and keeps them; one request at a time per model."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or load_settings()
        self._whisper = None
        self._whisper_lock = threading.Lock()
        self._piper: dict[str, object] = {}
        self._piper_lock = threading.Lock()
        self.device = ""

    # --- What is available ---------------------------------------------------------

    def can_transcribe(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False
        return True

    def voices(self) -> list[str]:
        """Languages Piper can speak: its package is installed and the voice file is there."""
        try:
            import piper  # noqa: F401
        except ImportError:
            return []
        return [lang for lang, name in _PIPER_VOICES.items() if (self.settings.voices_dir / name).exists()]

    # --- Speech to text -------------------------------------------------------------

    def _model(self):
        with self._whisper_lock:
            if self._whisper is None:
                self._whisper = self._load_whisper()
            return self._whisper

    def _load_whisper(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise SpeechError("Speech to text is not installed: pip install -r requirements-voice.txt") from error
        wanted = self.settings.whisper_device
        if wanted in ("auto", "cuda"):
            _add_cuda_libraries()
            try:
                model = WhisperModel(self._model_name("cuda"), device="cuda", compute_type="float16")
                # The first call on the GPU sets CUDA up (seconds); do it now, not on a question.
                model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="en", beam_size=1)
                self.device = "cuda"
                return model
            except Exception as error:  # noqa: BLE001 - no usable GPU: fall back to the CPU below
                if wanted == "cuda":
                    raise SpeechError(f"WHISPER_DEVICE is cuda, but the GPU cannot be used: {error}") from error
                logger.warning("Whisper falls back to the CPU: %s", error)
        self.device = "cpu"
        return WhisperModel(self._model_name("cpu"), device="cpu", compute_type="int8")

    def _model_name(self, device: str) -> str:
        if self.settings.whisper_model != "auto":
            return self.settings.whisper_model
        return "large-v3-turbo" if device == "cuda" else "small"

    def transcribe(self, data: bytes, hint: str = "ar", partial: bool = False) -> Transcript:
        """Text of a recording, in Arabic or English.

        The language is decided first (choose_language), then the recording is
        transcribed in that language. Letting Whisper pick freely failed on short or
        quiet Arabic: it wrote "Merhaba" in Latin letters or translated "شكرا" to
        "Thank you". Silence returns "" rather than the phrases Whisper invents for
        it. `partial` recordings are cut mid-word while the applicant speaks, so they
        are transcribed greedily for speed.
        """
        audio = read_wav(data)
        if audio.size < SAMPLE_RATE // 4:  # under a quarter of a second
            return Transcript("", hint)
        model = self._model()
        options = {"beam_size": 1 if partial else 5, "vad_filter": True, "condition_on_previous_text": False}
        with self._whisper_lock:
            language = self._language(model, audio, hint)
            if language:
                text, _ = self._transcribe_in(model, audio, language, options)
            else:
                arabic, arabic_score = self._transcribe_in(model, audio, "ar", options)
                english, english_score = self._transcribe_in(model, audio, "en", options)
                if english_score > arabic_score + _ARABIC_LEAN:
                    text, language = english, "en"
                else:
                    text, language = arabic, "ar"
        return Transcript(clean_transcript(text), language)

    @staticmethod
    def _transcribe_in(model, audio: np.ndarray, language: str, options: dict) -> tuple[str, float]:
        """The text in `language`, and how confident Whisper is in it (mean log-probability)."""
        segments = list(model.transcribe(audio, language=language, initial_prompt=_VOCABULARY[language], **options)[0])
        text = " ".join(segment.text for segment in segments).strip()
        score = float(np.mean([segment.avg_logprob for segment in segments])) if segments else float("-inf")
        return text, score

    @staticmethod
    def _language(model, audio: np.ndarray, hint: str) -> str | None:
        try:
            _, _, probabilities = model.detect_language(audio, vad_filter=True)
        except ValueError:  # the voice detector found no speech: the transcription will be empty
            return hint
        return choose_language(dict(probabilities), hint)

    # --- Text to speech ---------------------------------------------------------------

    def synthesize(self, text: str, language: str) -> bytes:
        """WAV audio of `text` read by the Piper voice of `language`."""
        if language not in self.voices():
            raise SpeechError(f"No {language} voice is installed on the server (see README: Voice setup).")
        with self._piper_lock:
            if language not in self._piper:
                from piper import PiperVoice

                self._piper[language] = PiperVoice.load(str(self.settings.voices_dir / _PIPER_VOICES[language]))
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as output:
                self._piper[language].synthesize_wav(text, output)
        return buffer.getvalue()

    def warm_up(self) -> None:
        """Load Whisper in the background, so the first spoken question is not slow."""
        if not self.can_transcribe():
            return

        def load() -> None:
            try:
                self._model()
            except Exception as error:  # noqa: BLE001 - logged; a spoken question reports it to the user
                logger.warning("Could not load Whisper: %s", error)

        threading.Thread(target=load, name="whisper-warm-up", daemon=True).start()

