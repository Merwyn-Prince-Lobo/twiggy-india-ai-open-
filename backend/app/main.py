import asyncio
import math
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mcp.server.streamable_http import TransportSecuritySettings

from app.api.auth_routes import router as auth_router
from app.api.genie_routes import router as genie_router
from app.api.routes import router
from app.agent.gemini import GeminiModel
from app.agent.mcp_client import McpToolSessionFactory
from app.db.database import SessionLocal, init_db
from app.mcp_server.server import create_mcp_server
from app.services.errors import ServiceError
from app.services.order_simulator import run_order_status_simulator


def _order_simulator_interval_seconds() -> float:
    configured = os.getenv("ORDER_SIMULATOR_INTERVAL_SECONDS")
    if configured is None or not configured.strip():
        return 30.0
    try:
        interval = float(configured)
    except ValueError as error:
        raise ValueError(
            "ORDER_SIMULATOR_INTERVAL_SECONDS must be a positive number"
        ) from error
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError(
            "ORDER_SIMULATOR_INTERVAL_SECONDS must be a positive finite number"
        )
    return interval


def _comma_separated_env(name: str, default: list[str]) -> list[str]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return [entry.strip() for entry in value.split(",") if entry.strip()]


def create_app() -> FastAPI:
    simulator_interval = _order_simulator_interval_seconds()
    mcp_server = create_mcp_server()
    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=_comma_separated_env(
            "MCP_ALLOWED_HOSTS",
            [
                "localhost",
                "localhost:*",
                "127.0.0.1",
                "127.0.0.1:*",
                "[::1]",
                "[::1]:*",
            ],
        ),
        allowed_origins=_comma_separated_env(
            "MCP_ALLOWED_ORIGINS",
            ["http://localhost:3000", "http://127.0.0.1:3000"],
        ),
    )
    mcp_http_app = mcp_server.streamable_http_app(
        transport_security=transport_security
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        init_db()
        async with mcp_server.session_manager.run():
            simulator_task = asyncio.create_task(
                run_order_status_simulator(
                    interval_seconds=simulator_interval,
                    session_factory=SessionLocal,
                )
            )
            try:
                yield
            finally:
                simulator_task.cancel()
                with suppress(asyncio.CancelledError):
                    await simulator_task

    application = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
    application.state.mcp_server = mcp_server
    application.state.order_simulator_interval_seconds = simulator_interval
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
