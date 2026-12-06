# Copyright (c) 2026 Король Дмитрий. All rights reserved.
# Проект «Лицей GPT». Автор — Король Дмитрий.

import logging
import time
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from .routes import auth, chat, docs, admin, push
from .config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

# Rate limiter
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[f"{settings.RATE_LIMIT_REQUESTS}/minute"] if settings.RATE_LIMIT_ENABLED else [],
)

app = FastAPI(title="Лицей GPT", version="1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS
if settings.CORS_ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

# Security headers middleware
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next: Callable) -> Response:
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time

    # Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["X-Request-ID"] = request.headers.get("x-request-id", "")
    response.headers["X-Process-Time"] = str(process_time)

    # HSTS (only in production with HTTPS)
    if settings.COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

    # CSP
    if settings.CSP_ENABLED:
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; " # Разрешает hljs и purify
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; " 
            "font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self' https://api.giga.chat wss:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "object-src 'none';"
        )
        response.headers["Content-Security-Policy"] = csp

    return response


# Logging middleware for audit
@app.middleware("http")
async def audit_logging_middleware(request: Request, call_next: Callable) -> Response:
    start_time = time.time()
    client_ip = get_remote_address(request)
    user_agent = request.headers.get("user-agent", "")

    response = await call_next(request)
    process_time = time.time() - start_time

    # Log security-relevant events
    if request.url.path.startswith("/api/auth/") or request.url.path.startswith("/api/admin/"):
        logging.info(
            "AUDIT: method=%s path=%s ip=%s ua=%s status=%d time=%.3fs",
            request.method, request.url.path, client_ip, user_agent[:100],
            response.status_code, process_time
        )

    return response


app.include_router(auth.router,  prefix="/api/auth",  tags=["auth"])
app.include_router(chat.router,  prefix="/api/chat",  tags=["chat"])
app.include_router(docs.router,  prefix="/api/docs",  tags=["docs"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(push.router,  prefix="/api/push",  tags=["push"])

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/manifest.json")
async def manifest():
    return FileResponse(
        FRONTEND / "manifest.json",
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
async def service_worker():
    return FileResponse(
        FRONTEND / "sw.js",
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )


@app.get("/favicon.ico")
async def favicon():
    return FileResponse(FRONTEND / "icons" / "192.png", media_type="image/png")


@app.get("/{full_path:path}")
async def spa(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return FileResponse(FRONTEND / "index.html")