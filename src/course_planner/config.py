from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_base_url: str = "http://host.docker.internal:11434/v1"
    llm_model: str = "qwen3:8b"
    llm_fallback_model: str = "qwen3:4b"
    llm_use_fallback: bool = False
    llm_api_key: str = ""
    llm_thinking_interactive: bool = False
    llm_thinking_ingestion: bool = True
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    catalog_subjects: str = Field(
        default="CS,INFO,ORIE,STSCI,MATH,ECE,BTRY,ECON",
        min_length=2,
        max_length=200,
    )
    log_level: str = "INFO"

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        normalized = value.upper()
        if normalized not in allowed:
            raise ValueError("LOG_LEVEL must be CRITICAL, ERROR, WARNING, INFO, or DEBUG")
        return normalized

    @field_validator("catalog_subjects")
    @classmethod
    def validate_subjects(cls, value: str) -> str:
        subjects = [item.strip().upper() for item in value.split(",") if item.strip()]
        if not subjects:
            raise ValueError("CATALOG_SUBJECTS must contain at least one subject")
        if any(not subject.isalpha() or len(subject) > 5 for subject in subjects):
            raise ValueError("CATALOG_SUBJECTS contains an invalid subject")
        return ",".join(dict.fromkeys(subjects))

    @property
    def active_model(self) -> str:
        return self.llm_fallback_model if self.llm_use_fallback else self.llm_model

    @property
    def subjects(self) -> tuple[str, ...]:
        return tuple(subject for subject in self.catalog_subjects.split(",") if subject)


@lru_cache
def get_settings() -> Settings:
    return Settings()
