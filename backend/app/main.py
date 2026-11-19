"""FastAPI application entry point."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.endpoints import chat, health
from app.core.config import get_settings
from app.core.exceptions import LLMQuotaError, LLMUnavailableError

settings = get_settings()

app = FastAPI(title="CvLAC RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_QUOTA_DETAIL = (
    "El proveedor del modelo alcanzó su límite de cuota. "
    "Espera un momento y vuelve a intentarlo."
)
_UNAVAILABLE_DETAIL = (
    "El proveedor del modelo no está disponible en este momento. "
    "Inténtalo de nuevo en unos segundos."
)


@app.exception_handler(LLMQuotaError)
async def _handle_llm_quota(
    request: Request, exc: LLMQuotaError
) -> JSONResponse:
    """Devuelve 429 en lugar de 500 cuando se agota la cuota del proveedor."""
    headers = None
    if exc.retry_after:
        headers = {"Retry-After": str(int(exc.retry_after))}
    return JSONResponse(
        status_code=429,
        content={"detail": _QUOTA_DETAIL},
        headers=headers,
    )


@app.exception_handler(LLMUnavailableError)
async def _handle_llm_unavailable(
    request: Request, exc: LLMUnavailableError
) -> JSONResponse:
    """Devuelve 503 cuando el proveedor está caído o no responde."""
    return JSONResponse(status_code=503, content={"detail": _UNAVAILABLE_DETAIL})


app.include_router(chat.router)
app.include_router(health.router)
