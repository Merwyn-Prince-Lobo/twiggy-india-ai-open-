import json
import logging
import os
from collections.abc import AsyncIterator
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials

from app.agent.gemini import GeminiModel
from app.agent.genie import GenieAgent, GenieAgentError
from app.agent.llm import LlmConfigurationError, LlmProviderError
from app.agent.mcp_client import McpToolSessionFactory
from app.api.dependencies import CurrentUser, DbSession, bearer_scheme
from app.api.schemas import GenieChatRequest
from app.services.errors import ServiceError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/genie")


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat")
def genie_chat_endpoint(
    payload: GenieChatRequest,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> StreamingResponse:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        language_model = request.app.state.language_model_factory()
    except LlmConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    agent = GenieAgent(
        language_model,
        request.app.state.mcp_tool_session_factory,
    )

    async def events() -> AsyncIterator[str]:
        try:
            async for event in agent.stream_turn(
                session=session,
                user=user,
                message=payload.message,
                conversation_id=payload.conversation_id,
                access_token=credentials.credentials,
            ):
                yield _sse(event)
        except (
            GenieAgentError,
            LlmProviderError,
            ServiceError,
            httpx2.HTTPError,
        ) as error:
            logger.exception("Genie chat turn failed")
            yield _sse({"type": "error", "detail": str(error)})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
