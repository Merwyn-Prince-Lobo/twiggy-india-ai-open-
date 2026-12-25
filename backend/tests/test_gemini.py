import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai.errors import APIError

from app.agent.gemini import GeminiModel, _gemini_contents
from app.agent.llm import ChatMessage, LlmProviderError, ToolCall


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
