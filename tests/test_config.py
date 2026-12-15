"""Settings from the environment (Task 15)."""

import re
from dataclasses import fields

import pytest

from src import config
from src.config import PROJECT_ROOT, Settings, load_settings

EXAMPLE = dict(re.findall(r"^([A-Z_]+)=(.*)$", (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8"), re.MULTILINE))


@pytest.fixture
def clean(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """No .env file and none of our variables."""
    monkeypatch.setattr(config, "load_dotenv", lambda path: None)
    for name in EXAMPLE:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_the_example_file_gives_exactly_the_defaults(clean) -> None:
    defaults = load_settings()
    for name, value in EXAMPLE.items():
        clean.setenv(name, value)

    assert load_settings() == defaults


def test_every_setting_is_in_the_example_file_and_the_readme(clean) -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    for field in fields(Settings):
        assert field.name.upper() in EXAMPLE
    assert [name for name in EXAMPLE if f"`{name}`" not in readme] == []


def test_the_example_file_holds_no_secret() -> None:
    assert EXAMPLE["GOOGLE_API_KEY"] == EXAMPLE["REVIEWER_API_KEY"] == ""


def test_a_line_left_empty_means_the_default(clean) -> None:
    defaults = load_settings()
    for name in EXAMPLE:
        clean.setenv(name, "")

    assert load_settings() == defaults


@pytest.mark.parametrize(("name", "value"), [
    ("TOP_K", "four"), ("MAX_RETRIES", "2.5"), ("QUALITY_THRESHOLD", "high"), ("TOP_K", "0"), ("MAX_RETRIES", "-1"),
    ("QUALITY_THRESHOLD", "7"), ("CHUNK_OVERLAP", "1000"), ("LLM_PROVIDER", "openai"), ("SESSION_DAYS", "0"),
    ("RETRIEVAL_MIN_SCORE", "nan"), ("API_ALLOWED_ORIGINS", "*"),
])
def test_a_bad_value_is_refused_and_named(clean, name: str, value: str) -> None:
    clean.setenv(name, value)

    with pytest.raises(ValueError, match=name):
        load_settings()
