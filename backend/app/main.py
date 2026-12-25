from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth_routes import router as auth_router
from app.api.genie_routes import router as genie_router
from app.api.routes import router
from app.agent.gemini import GeminiModel
from app.agent.mcp_client import McpToolSessionFactory
from app.db.database import init_db
from app.mcp_server.server import create_mcp_server
from app.services.errors import ServiceError


def create_app() -> FastAPI:
    mcp_server = create_mcp_server()
    mcp_http_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        init_db()
        async with mcp_server.session_manager.run():
            yield

    application = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
    application.state.mcp_server = mcp_server
    application.state.language_model_factory = GeminiModel.from_environment
    application.state.mcp_tool_session_factory = McpToolSessionFactory()
    application.include_router(router)
    application.include_router(auth_router)
    application.include_router(genie_router)

    web_origins = [
        origin.strip()
        for origin in (
            os.getenv("WEB_ORIGINS")
            or "http://localhost:3000,http://127.0.0.1:3000"
        ).split(",")
        if origin.strip()
    ]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=web_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.exception_handler(ServiceError)
    async def handle_service_error(
        _: Request, error: ServiceError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content={"detail": str(error)},
        )

    application.mount("/", mcp_http_app)
    return application


app = create_app()
