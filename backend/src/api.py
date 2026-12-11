from contextlib import asynccontextmanager

from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi import FastAPI
from mcp.server.transport_security import TransportSecuritySettings
import src.settings as settings
from .infra.controllers import (
    movies_controller,
    auth_controller,
    watch_events_controller,
    users_controller,
)
from .application.exceptions import (
    APIException,
    validation_exception_handler,
    http_exception_handler,
    generic_exception_handler,
    unhandled_exception_handler,
)
from .infra.logging import configure_logging
from .infra.logging.middleware import LoggingMiddleware
from .infra.mcp_server import mcp


_mcp_session_started = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    global _mcp_session_started
    if _mcp_session_started:
        yield
        return
    async with mcp.session_manager.run():
        _mcp_session_started = True
        yield


api = FastAPI(
    title="The Movie Project API",
    swagger_ui_parameters={
        "syntaxHighlight": {"theme": "arta"},
        "tryItOutEnabled": True,
    },
    lifespan=lifespan,
)

api.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL] if settings.FRONTEND_URL else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api.add_middleware(LoggingMiddleware)

api.add_exception_handler(RequestValidationError, validation_exception_handler)
api.add_exception_handler(StarletteHTTPException, http_exception_handler)
api.add_exception_handler(APIException, generic_exception_handler)
api.add_exception_handler(Exception, unhandled_exception_handler)

api.include_router(auth_controller)
api.include_router(users_controller)
api.include_router(movies_controller)
api.include_router(watch_events_controller)


@api.get("/")
def hello_world():
    return "The Movie Project"


api.mount(
    "/",
    mcp.streamable_http_app(
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        )
    ),
)
