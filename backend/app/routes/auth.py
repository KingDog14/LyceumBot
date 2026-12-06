# Copyright (c) 2026 Король Дмитрий. All rights reserved.
# Проект «Лицей GPT». Автор — Король Дмитрий.

import re
import uuid
import time
from fastapi import APIRouter, HTTPException, Response, Depends
from pydantic import BaseModel, Field

from ..db import DB, format_code
from ..config import settings
from ..auth import create_token, get_current_user, get_optional_user

router = APIRouter()
db = DB(settings.DB_PATH)

# In-memory store for QR login tokens (use Redis in production)
_qr_tokens: dict = {}


def _normalize_code(c: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (c or "").upper())


def _public(u: dict) -> dict:
    return {
        "id": u["id"],
        "name": u["name"],
        "role": u["role"],
        "code": u["access_code"],
        "code_formatted": format_code(u["access_code"]),
        "is_admin": u["role"] == "admin",
    }


def _set_cookie(resp: Response, token: str):
    resp.set_cookie(
        "access_token", token,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        max_age=settings.TOKEN_TTL_MIN * 60,
    )


class OnboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: str = "student"


class CodeIn(BaseModel):
    code: str


@router.get("/me")
def me(user=Depends(get_current_user)):
    return _public(user)


@router.post("/onboard")
def onboard(data: OnboardIn, resp: Response, user=Depends(get_optional_user)):
    if user:
        return _public(user)

    if data.role not in ("student", "teacher", "parent"):
        raise HTTPException(400, "Invalid role")

    reserved = settings.ADMIN_CODES
    code = db.generate_unique_code(reserved)
    uid = db.create_user(code, data.name.strip(), data.role)
    _set_cookie(resp, create_token(uid, data.role))
    return _public(db.get_user_by_id(uid))


@router.post("/login-code")
def login_code(data: CodeIn, resp: Response):
    code = _normalize_code(data.code)
    if len(code) < 4:
        raise HTTPException(400, "Неверный код")

    if code in settings.ADMIN_CODES:
        u = db.get_user_by_code(code)
        if not u:
            uid = db.create_user(code, "Админ", "admin")
            u = db.get_user_by_id(uid)
        _set_cookie(resp, create_token(u["id"], "admin"))
        return _public(u)

    u = db.get_user_by_code(code)
    if not u:
        raise HTTPException(404, "Код не найден")
    _set_cookie(resp, create_token(u["id"], u["role"]))
    return _public(u)


@router.post("/logout")
def logout(resp: Response):
    resp.delete_cookie("access_token")
    return {"ok": True}


# ============================================================
# QR Login
# ============================================================

class QRGenerateOut(BaseModel):
    qr_token: str
    expires_at: int
    deep_link: str


@router.post("/qr/generate", response_model=QRGenerateOut)
def qr_generate(user=Depends(get_current_user)):
    """Generate a QR login token for the current user."""
    qr_token = uuid.uuid4().hex[:16]
    expires_at = int(time.time()) + 300  # 5 minutes

    _qr_tokens[qr_token] = {
        "user_id": user["id"],
        "created_at": int(time.time()),
        "expires_at": expires_at,
        "status": "pending",  # pending, scanned, authorized, expired
    }

    # Deep link for mobile app
    deep_link = f"lyceum-gpt://qr-login?token={qr_token}"

    return QRGenerateOut(
        qr_token=qr_token,
        expires_at=expires_at,
        deep_link=deep_link,
    )


class QRStatusOut(BaseModel):
    status: str
    user: dict | None = None


@router.get("/qr/status/{qr_token}", response_model=QRStatusOut)
def qr_status(qr_token: str):
    """Poll for QR login status."""
    token_data = _qr_tokens.get(qr_token)
    if not token_data:
        raise HTTPException(404, "QR token not found")

    if time.time() > token_data["expires_at"]:
        token_data["status"] = "expired"
        return QRStatusOut(status="expired")

    if token_data["status"] == "authorized":
        u = db.get_user_by_id(token_data["user_id"])
        return QRStatusOut(status="authorized", user=_public(u))

    return QRStatusOut(status=token_data["status"])


class QRCallbackIn(BaseModel):
    qr_token: str


@router.post("/qr/callback")
def qr_callback(data: QRCallbackIn, resp: Response):
    """Called by mobile app after scanning QR code."""
    qr_token = data.qr_token
    token_data = _qr_tokens.get(qr_token)
    if not token_data:
        raise HTTPException(404, "QR token not found")

    if time.time() > token_data["expires_at"]:
        raise HTTPException(400, "QR token expired")

    if token_data["status"] != "pending":
        raise HTTPException(400, "QR token already used")

    # Mark as scanned, then authorize
    token_data["status"] = "scanned"
    token_data["status"] = "authorized"

    u = db.get_user_by_id(token_data["user_id"])
    _set_cookie(resp, create_token(u["id"], u["role"]))
    return _public(u)