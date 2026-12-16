"""Typed U4 errors with fixed public messages (domain-entities.md section 6).

The public message is safe to show a student: it never contains model output, prompt text,
or student data (NFR-3.1, SECURITY-15).
"""

MODEL_UNAVAILABLE = (
    "The model runtime is not reachable. Start Ollama (`ollama serve`), make sure the model "
    "is pulled, and check the health page."
)
MODEL_OUTPUT = "The assistant could not produce a valid answer. Please try again."
STATE = "Please complete the previous step first."


class AgentError(Exception):
    """Base class for U4 errors. `public_message` is what the UI may show."""

    public_message: str = MODEL_OUTPUT

    def __init__(self, public_message: str | None = None) -> None:
        if public_message is not None:
            self.public_message = public_message
        super().__init__(self.public_message)


class ModelUnavailableError(AgentError):
    """The breaker is open, or the model did not answer within 3 attempts."""

    public_message = MODEL_UNAVAILABLE


class ModelOutputError(AgentError):
    """Every attempt returned output that failed schema validation."""

    public_message = MODEL_OUTPUT


class ServiceInputError(AgentError):
    """Input broke a U4 limit; the message names the field and the limit (NFR-4.3)."""


class StateError(AgentError):
    """A service step was called before the step it depends on."""

    public_message = STATE
