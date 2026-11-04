"""Minimal passcode auth (SPEC.md section 10).

Section 10 is short and deliberately so: one optional environment variable
`KITCHENFORGE_PASSCODE`, and when it is set a simple passcode page behind an
HttpOnly cookie that lasts 30 days. When it is unset there is no login at all.
No users, no roles, no password store.

The cookie carries an HMAC of the passcode rather than the passcode itself, so a
stolen database or a leaked log line is not a leaked secret; changing the
passcode invalidates every existing cookie, which is the wanted behaviour. The
HMAC key is random per installation and lives on the data volume, so a captured
cookie cannot be brute-forced against a key every install shares.

`/api` and the recipe photos under `/images` are guarded. Everything else is the
static SPA shell, and the login screen itself lives in that shell, so it has to
load before a cookie exists.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.db import DATA_DIR
from app.schemas import AuthStatus, LoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])

COOKIE_NAME = "kitchenforge_session"
# SPEC.md section 10: the cookie lasts 30 days.
COOKIE_MAX_AGE_SECONDS = 30 * 24 * 60 * 60
SECRET_FILE = DATA_DIR / "cookie-secret"
_SECRET_BYTES = 32
_cookie_secret: bytes | None = None


def load_cookie_secret(path: Path = SECRET_FILE) -> bytes:
    """The per-installation HMAC key, created on first use.

    `O_EXCL` makes the first writer win, so two processes starting at once still
    agree on one key. The file survives restarts on the data volume; deleting it
    logs every device out.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        existing = path.read_bytes()
        if len(existing) >= _SECRET_BYTES:
            return existing
        # A truncated file (crash mid-write) is replaced rather than trusted.
        path.unlink()
        return load_cookie_secret(path)
    secret = secrets.token_bytes(_SECRET_BYTES)
    with os.fdopen(fd, "wb") as handle:
        handle.write(secret)
    return secret


def cookie_secret() -> bytes:
    """The cached HMAC key (read from disk once per process)."""
    global _cookie_secret
    if _cookie_secret is None:
        _cookie_secret = load_cookie_secret()
    return _cookie_secret


def get_passcode() -> str | None:
    """The configured passcode, or None when auth is disabled (SPEC.md 10).

    Read on every call rather than cached at import so that setting the variable
    (or a test) takes effect without a restart. An empty string means "disabled",
    matching "Wenn nicht gesetzt: kein Login".
    """
    value = os.environ.get("KITCHENFORGE_PASSCODE")
    if value is None or value == "":
        return None
    return value


def auth_required() -> bool:
    """True when a passcode protects this instance (SPEC.md section 10)."""
    return get_passcode() is not None


def cookie_token(passcode: str) -> str:
    """The cookie value for a passcode: an HMAC, never the passcode itself."""
    return hmac.new(cookie_secret(), passcode.encode("utf-8"), hashlib.sha256).hexdigest()


def is_authenticated(request: Request) -> bool:
    """Whether the request carries a valid session cookie (SPEC.md section 10)."""
    passcode = get_passcode()
    if passcode is None:
        # No passcode configured: section 10 wants no login, so everyone is in.
        return True
    provided = request.cookies.get(COOKIE_NAME)
    if not provided:
        return False
    return hmac.compare_digest(provided, cookie_token(passcode))


@router.get("/status", response_model=AuthStatus)
def auth_status(request: Request) -> AuthStatus:
    """Tell the client whether to show the login screen at all (SPEC.md 10).

    Unauthenticated on purpose: the frontend must be able to ask this before it
    holds a cookie, otherwise it could not tell "no auth" from "not logged in".
    """
    return AuthStatus(
        required=auth_required(),
        authenticated=is_authenticated(request),
    )


@router.post("/login", response_model=AuthStatus)
def login(payload: LoginRequest, response: Response) -> AuthStatus:
    """Check the passcode and set the 30 day cookie (SPEC.md section 10)."""
    passcode = get_passcode()
    if passcode is None:
        # Nothing to log in to; the client should just continue.
        return AuthStatus(required=False, authenticated=True)
    if not hmac.compare_digest(payload.passcode, passcode):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Falscher Passcode."
        )
    response.set_cookie(
        COOKIE_NAME,
        cookie_token(passcode),
        max_age=COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return AuthStatus(required=True, authenticated=True)


@router.post("/logout", response_model=AuthStatus)
def logout(response: Response) -> AuthStatus:
    """Drop the session cookie (SPEC.md section 10)."""
    response.delete_cookie(COOKIE_NAME, path="/")
    return AuthStatus(required=auth_required(), authenticated=False)


class PasscodeMiddleware(BaseHTTPMiddleware):
    """Reject unauthenticated `/api` and `/images` calls with 401 (SPEC.md 10).

    Runs in front of the routers so a new endpoint cannot forget the check. The
    handful of paths that must work *before* login are listed in `PUBLIC_PATHS`.
    """

    # Reachable without a cookie: the health probe (compose depends on it) and
    # the two auth endpoints the login screen itself calls.
    PUBLIC_PATHS = {
        "/api/health",
        "/api/auth/status",
        "/api/auth/login",
        "/api/auth/logout",
    }

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if (
            not auth_required()
            or path in self.PUBLIC_PATHS
            or not _is_protected(path)
        ):
            return await call_next(request)
        if is_authenticated(request):
            return await call_next(request)
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Nicht angemeldet."},
        )


def _is_protected(path: str) -> bool:
    """True for `/api`, the recipe photos under `/images`, and below them."""
    return path in ("/api", "/images") or path.startswith(("/api/", "/images/"))


def require_auth(request: Request) -> None:
    """A FastAPI dependency for endpoints that must never be public."""
    if not is_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Nicht angemeldet."
        )


# Re-exported for the tests and for wiring in main.py.
__all__ = [
    "COOKIE_MAX_AGE_SECONDS",
    "COOKIE_NAME",
    "PasscodeMiddleware",
    "auth_required",
    "cookie_token",
    "get_passcode",
    "is_authenticated",
    "router",
]
