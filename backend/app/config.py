# Copyright (c) 2026 Король Дмитрий. All rights reserved.
# Проект «Лицей GPT». Автор — Король Дмитрий.

import os
import re
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _normalize_code(c: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (c or "").upper())


def _as_bool(v, default=False):
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    # Security: JWT
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    ALGORITHM = "HS256"
    TOKEN_TTL_MIN = 60 * 24 * 30  # 30 days instead of 1 year

    # Security: Cookies
    COOKIE_SECURE = _as_bool(os.getenv("COOKIE_SECURE"), True)
    COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "strict")

    # Security: Rate limiting
    RATE_LIMIT_ENABLED = _as_bool(os.getenv("RATE_LIMIT_ENABLED"), True)
    RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
    RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "60"))

    # Security: File upload
    MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
    ALLOWED_UPLOAD_EXTS = {".txt", ".md", ".log", ".pdf", ".docx", ".xlsx", ".csv"}

    # Security: External API
    GIGACHAT_VERIFY_SSL = _as_bool(os.getenv("GIGACHAT_VERIFY_SSL"), True)

    # Security: CSP
    CSP_ENABLED = _as_bool(os.getenv("CSP_ENABLED"), True)

    # Security: CORS
    CORS_ALLOWED_ORIGINS = os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if os.getenv("CORS_ALLOWED_ORIGINS") else []

    # DB & Uploads
    DB_PATH = os.getenv("DB_PATH", str(ROOT / "backend" / "rag_bot.db"))
    UPLOADS_DIR = os.getenv("UPLOADS_DIR", str(ROOT / "backend" / "uploads"))

    # Auth
    ADMIN_CODES = {
        _normalize_code(c)
        for c in os.getenv("ADMIN_CODES", "").split(",")
        if _normalize_code(c)
    }

    # GigaChat
    GIGACHAT_BASE_URL = os.getenv("GIGACHAT_BASE_URL", "https://api.giga.chat/v1")
    GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-2")
    GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS", "")
    GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
    GIGACHAT_VERIFY_SSL = _as_bool(os.getenv("GIGACHAT_VERIFY_SSL"), True)
    GIGACHAT_TIMEOUT = float(os.getenv("GIGACHAT_TIMEOUT", "60"))
    # Disable proxy for GigaChat to avoid socks4 proxy issues
    GIGACHAT_PROXY = os.getenv("GIGACHAT_PROXY", "")


def _normalize_code(c: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (c or "").upper())


def _as_bool(v, default=False):
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


settings = Settings()