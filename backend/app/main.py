from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.auth_routes import router as auth_router
from app.api.routes import router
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
    application.include_router(router)
    application.include_router(auth_router)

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
