from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    provider_id: str | None = None
    thought_signature: bytes | None = None


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_name: str | None = None
    tool_call_id: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()


@dataclass(frozen=True)
class ModelChunk:
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


class LanguageModel(Protocol):
    def stream_response(
        self,
        *,
        system_instruction: str,
        messages: list[ChatMessage],
        tools: list[ToolDefinition],
    ) -> AsyncIterator[ModelChunk]: ...

    async def aclose(self) -> None: ...


class LlmConfigurationError(Exception):
    pass


RateLimitPeriod = Literal["daily", "per_minute", "unknown"]


class LlmProviderError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        rate_limit_period: RateLimitPeriod | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.rate_limit_period = rate_limit_period

    @property
    def user_message(self) -> str:
        if self.status_code == 429:
            if self.rate_limit_period == "daily":
                return (
                    "Gemini's daily request quota is exhausted. "
                    "Try again after it resets."
                )
            if self.rate_limit_period == "per_minute":
                return (
                    "Gemini's per-minute request limit was reached. "
                    "Wait about a minute before retrying."
                )
            return "Gemini's request limit was reached. Please wait before retrying."
        if self.status_code == 503:
            return (
                "Gemini is temporarily unavailable after automatic retries. "
                "Please try again shortly."
            )
        return "Gemini couldn't complete the request. Please try again."

    @property
    def retryable(self) -> bool:
        return self.status_code == 429 and self.rate_limit_period != "daily"
