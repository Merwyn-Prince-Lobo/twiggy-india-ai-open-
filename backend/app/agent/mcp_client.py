import json
import os
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.agent.llm import ToolDefinition

DEFAULT_MCP_URL = "http://127.0.0.1:8000/mcp"


class ToolSession(Protocol):
    async def list_tools(self) -> list[ToolDefinition]: ...

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any: ...


class ToolSessionFactory(Protocol):
    def connect(
        self, access_token: str
    ) -> AbstractAsyncContextManager[ToolSession]: ...


class McpToolSession:
    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def list_tools(self) -> list[ToolDefinition]:
        response = await self._session.list_tools()
        return [
            ToolDefinition(
                name=tool.name,
                description=tool.description or "",
                input_schema=tool.input_schema,
            )
            for tool in response.tools
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        result = await self._session.call_tool(name, arguments)
        if result.is_error:
            text = " ".join(
                item.text for item in result.content if hasattr(item, "text")
            )
            return {"error": text or f"MCP tool {name} failed"}
        if result.structured_content is not None:
            return result.structured_content

        text_parts = [
            item.text for item in result.content if hasattr(item, "text")
        ]
        if not text_parts:
            return {}
        text = "\n".join(text_parts)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}


class McpToolSessionFactory:
    @asynccontextmanager
    async def connect(
        self, access_token: str
    ) -> AsyncGenerator[ToolSession, None]:
        url = (
            os.getenv("MCP_SERVER_URL")
            or os.getenv("MCP_RESOURCE_URL")
            or DEFAULT_MCP_URL
        )
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30.0,
        ) as http_client:
            async with streamable_http_client(
                url, http_client=http_client
            ) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    yield McpToolSession(session)
