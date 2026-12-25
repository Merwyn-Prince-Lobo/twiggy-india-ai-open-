import asyncio
import logging
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai.errors import APIError

import app.agent.gemini as gemini_module
from app.agent.gemini import GeminiModel, _gemini_contents, _quota_period
from app.agent.llm import ChatMessage, LlmProviderError, ToolCall


@pytest.fixture(autouse=True)
def _disable_provider_waits_for_mocked_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_wait() -> None:
        return None

    monkeypatch.setattr(gemini_module, "_wait_for_request_slot", no_wait)


def _model() -> GeminiModel:
    return GeminiModel(api_key="test-only", model_name="test-model")


def test_function_response_omits_local_tool_call_id() -> None:
    contents = _gemini_contents(
        [
            ChatMessage(
                role="assistant",
                content="",
                tool_calls=(
                    ToolCall(
                        id="local-call-id",
                        name="search_restaurants",
                        arguments={"city": "Bengaluru"},
                    ),
                ),
            ),
            ChatMessage(
                role="tool",
                content='{"result":[]}',
                tool_name="search_restaurants",
            )
        ]
    )

    assert contents[0].parts[0].function_call.id is None
    assert contents[1].parts[0].function_response.id is None


def test_function_response_preserves_provider_call_id() -> None:
    contents = _gemini_contents(
        [
            ChatMessage(
                role="assistant",
                content="",
                tool_calls=(
                    ToolCall(
                        id="local-call-id",
                        name="search_restaurants",
                        arguments={"city": "Bengaluru"},
                        provider_id="provider-call-id",
                        thought_signature=b"provider-signature",
                    ),
                ),
            ),
            ChatMessage(
                role="tool",
                content='{"result":[]}',
                tool_name="search_restaurants",
                tool_call_id="provider-call-id",
            ),
        ]
    )

    assert contents[0].parts[0].function_call.id == "provider-call-id"
    assert contents[0].parts[0].thought_signature == b"provider-signature"
    assert contents[1].parts[0].function_response.id == "provider-call-id"


def test_model_request_slots_are_spaced_for_ten_per_minute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gemini_module, "_next_request_slot", 0.0)

    assert gemini_module._reserve_request_slot(0.0) == 0.0
    assert gemini_module._reserve_request_slot(1.0) == 5.0
    assert gemini_module._reserve_request_slot(7.0) == 5.0


def test_stream_preserves_function_call_thought_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _model()

    async def generate_content_stream(**_: Any) -> Any:
        async def chunks() -> Any:
            yield SimpleNamespace(
                text="",
                candidates=[
                    SimpleNamespace(
                        content=SimpleNamespace(
                            parts=[
                                SimpleNamespace(
                                    function_call=SimpleNamespace(
                                        id="provider-call-id",
                                        name="search_restaurants",
                                        args={"city": "Bengaluru"},
                                    ),
                                    thought_signature=b"provider-signature",
                                )
                            ]
                        )
                    )
                ],
            )

        return chunks()

    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        generate_content_stream,
    )

    async def collect() -> list[Any]:
        try:
            return [
                chunk
                async for chunk in model.stream_response(
                    system_instruction="test",
                    messages=[],
                    tools=[],
                )
            ]
        finally:
            await model.aclose()

    chunks = asyncio.run(collect())

    assert chunks[-1].tool_calls[0].thought_signature == b"provider-signature"


def test_gemini_awaits_stream_creation_and_yields_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _model()

    async def generate_content_stream(**_: Any) -> Any:
        async def chunks() -> Any:
            yield SimpleNamespace(text="Hello.", candidates=[])

        return chunks()

    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        generate_content_stream,
    )

    async def collect() -> list[Any]:
        try:
            return [
                chunk
                async for chunk in model.stream_response(
                    system_instruction="test",
                    messages=[],
                    tools=[],
                )
            ]
        finally:
            await model.aclose()

    chunks = asyncio.run(collect())

    assert [chunk.text for chunk in chunks] == ["Hello."]


def test_gemini_preserves_retryable_provider_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _model()

    async def fail_to_create_stream(**_: Any) -> Any:
        raise APIError(429, {})

    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        fail_to_create_stream,
    )

    async def collect() -> None:
        try:
            async for _ in model.stream_response(
                system_instruction="test",
                messages=[],
                tools=[],
            ):
                pass
        finally:
            await model.aclose()

    with pytest.raises(LlmProviderError) as error:
        asyncio.run(collect())
    assert error.value.status_code == 429
    assert error.value.rate_limit_period == "unknown"
    assert error.value.retryable
    assert "request limit" in error.value.user_message


@pytest.mark.parametrize(
    ("quota_id", "expected_period"),
    [
        ("GenerateRequestsPerDayPerProjectPerModel", "daily"),
        ("GenerateRequestsPerMinutePerProjectPerModel", "per_minute"),
    ],
)
def test_quota_period_uses_provider_quota_identifier(
    quota_id: str,
    expected_period: str,
) -> None:
    details = {
        "error": {
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [{"quotaId": quota_id}],
                }
            ]
        }
    }

    assert _quota_period(details) == expected_period


def test_daily_limit_is_not_retryable_and_has_clear_user_message() -> None:
    error = LlmProviderError(
        "provider failure",
        status_code=429,
        rate_limit_period="daily",
    )

    assert not error.retryable
    assert "daily request quota" in error.user_message


def test_per_minute_limit_message_is_actionable() -> None:
    error = LlmProviderError(
        "provider failure",
        status_code=429,
        rate_limit_period="per_minute",
    )

    assert error.retryable
    assert "Wait about a minute" in error.user_message


def test_service_unavailable_message_reports_backoff_retries() -> None:
    error = LlmProviderError("provider failure", status_code=503)

    assert not error.retryable
    assert "temporarily unavailable after automatic retries" in error.user_message


def test_503_retries_with_exponential_backoff_before_emitting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _model()
    requests = 0
    delays: list[int] = []

    async def wait(delay: int) -> None:
        delays.append(delay)

    async def generate_content_stream(**_: Any) -> Any:
        nonlocal requests
        requests += 1
        if requests == 1:
            raise APIError(503, {"error": {"message": "temporary outage"}})

        async def chunks() -> Any:
            yield SimpleNamespace(text="Recovered.", candidates=[])

        return chunks()

    monkeypatch.setattr("app.agent.gemini._wait_for_retry", wait)
    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        generate_content_stream,
    )

    async def collect() -> list[Any]:
        try:
            return [
                chunk
                async for chunk in model.stream_response(
                    system_instruction="test",
                    messages=[],
                    tools=[],
                )
            ]
        finally:
            await model.aclose()

    chunks = asyncio.run(collect())

    assert requests == 2
    assert delays == [1]
    assert [chunk.text for chunk in chunks] == ["Recovered."]


def test_503_after_stream_output_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _model()
    requests = 0
    delays: list[int] = []

    async def wait(delay: int) -> None:
        delays.append(delay)

    async def generate_content_stream(**_: Any) -> Any:
        nonlocal requests
        requests += 1

        async def chunks() -> Any:
            yield SimpleNamespace(text="Partial.", candidates=[])
            raise APIError(503, {"error": {"message": "temporary outage"}})

        return chunks()

    monkeypatch.setattr("app.agent.gemini._wait_for_retry", wait)
    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        generate_content_stream,
    )

    async def collect() -> None:
        try:
            async for _ in model.stream_response(
                system_instruction="test",
                messages=[],
                tools=[],
            ):
                pass
        finally:
            await model.aclose()

    with pytest.raises(LlmProviderError) as error:
        asyncio.run(collect())

    assert error.value.status_code == 503
    assert requests == 1
    assert delays == []


def test_provider_error_body_is_logged_with_api_key_redacted(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    api_key = "mock-provider-key"
    monkeypatch.setenv("LLM_API_KEY", api_key)
    model = GeminiModel(api_key=api_key, model_name="test-model")

    async def fail_to_create_stream(**_: Any) -> Any:
        raise APIError(
            400,
            {"error": {"message": f"Bad request involving {api_key}"}},
        )

    monkeypatch.setattr(
        model._client.aio.models,
        "generate_content_stream",
        fail_to_create_stream,
    )

    async def collect() -> None:
        try:
            async for _ in model.stream_response(
                system_instruction="test",
                messages=[],
                tools=[],
            ):
                pass
        finally:
            await model.aclose()

    with caplog.at_level(logging.ERROR, logger="app.agent.gemini"):
        with pytest.raises(LlmProviderError):
            asyncio.run(collect())

    assert "Bad request involving" in caplog.text
    assert api_key not in caplog.text
