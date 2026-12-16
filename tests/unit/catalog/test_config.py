import pytest
from pydantic import ValidationError

from course_planner.config import Settings


def test_settings_defaults_and_fallback() -> None:
    settings = Settings(llm_use_fallback=True)
    assert settings.active_model == "qwen3:4b"
    assert settings.subjects == ("CS", "INFO", "ORIE", "STSCI", "MATH", "ECE", "BTRY", "ECON")


def test_settings_normalizes_subjects() -> None:
    settings = Settings(catalog_subjects="cs, info, CS")
    assert settings.catalog_subjects == "CS,INFO"


def test_settings_rejects_bad_log_level() -> None:
    with pytest.raises(ValidationError):
        Settings(log_level="trace")
