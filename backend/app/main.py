from contextlib import asynccontextmanager
import json
import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import AsyncSessionLocal, init_db
from app.api.router import api_router

logger = logging.getLogger("syndatax")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail fast on insecure production security config
    settings.validate_security_config()
    # Initialize DB schema
    try:
        await init_db()
    except Exception as e:
        logger.warning(json.dumps({"event": "db_init_warning", "error": type(e).__name__}))
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Integrated molecular biology research and DNA engineering platform.",
    lifespan=lifespan,
)

# Enable CORS for frontend Vite dev server & configured production origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def structured_logging_middleware(request: Request, call_next):
    req_id = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.error(json.dumps({
            "event": "http_error",
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "error_type": type(exc).__name__,
            "duration_ms": duration_ms,
        }))
        raise
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/auth/"):
        response.headers["Cache-Control"] = "no-store"
    if settings.ENVIRONMENT in ("production", "prod", "staging"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    # Never log Authorization headers, cookies, tokens, passwords, or request bodies
    logger.info(json.dumps({
        "event": "http_request",
        "request_id": req_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": duration_ms,
    }))
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(json.dumps({
        "event": "unhandled_exception",
        "method": request.method,
        "path": request.url.path,
        "error_type": type(exc).__name__,
    }))
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again or contact an administrator."},
    )


app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
    }


@app.get("/ready")
async def readiness():
    """Readiness probe verifying active database connectivity."""
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {
            "status": "ready",
            "database": "connected",
            "dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
            "version": settings.VERSION,
        }
    except Exception as exc:
        logger.error(json.dumps({"event": "readiness_failed", "error_type": type(exc).__name__}))
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )
