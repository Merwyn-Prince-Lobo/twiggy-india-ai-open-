import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials

from app.agent.genie import GenieAgent, GenieAgentError
from app.agent.llm import LlmConfigurationError, LlmProviderError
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
            logger.error("Genie chat turn failed (%s)", type(error).__name__)
            provider_error = (
                error if isinstance(error, LlmProviderError) else None
            )
            yield _sse(
                {
                    "type": "error",
                    "detail": (
                        provider_error.user_message
                        if provider_error is not None
                        else str(error)
                    ),
                    "provider_status_code": (
                        provider_error.status_code
                        if provider_error is not None
                        else None
                    ),
                    "rate_limit_period": (
                        provider_error.rate_limit_period
                        if provider_error is not None
                        else None
                    ),
                    "retryable": (
                        provider_error.retryable
                        if provider_error is not None
                        else False
                    ),
                }
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
