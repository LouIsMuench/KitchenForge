"""Client op-IDs for the APK's offline outbox (SPEC.md section 2, stage B).

The APK sends every write with an `X-Op-Id` header. The first request with an
ID runs normally; the `before_commit` hook records the ID in the *same*
transaction as the write, and the answer is stored afterwards. A retry with
the same ID (the phone never saw the answer) gets the stored answer back and
changes nothing, so a create can never turn into a duplicate or a false 409.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta

from sqlalchemy import event
from sqlalchemy.orm import Session as OrmSession
from sqlmodel import Session, delete
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.db import engine
from app.models import AppliedOp

HEADER = "x-op-id"
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
KEEP = timedelta(days=30)
_VALID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

# The op of the request being handled; set by the middleware, read by the hook.
_current: ContextVar[dict | None] = ContextVar("kitchenforge_op", default=None)


@event.listens_for(OrmSession, "before_commit")
def _record(session: OrmSession) -> None:
    op = _current.get()
    if op is not None and not op["recorded"]:
        session.add(AppliedOp(op_id=op["id"], created_at=datetime.now(UTC)))
        op["recorded"] = True


def _lookup(op_id: str) -> AppliedOp | None:
    with Session(engine) as session:
        return session.get(AppliedOp, op_id)


def _store(op_id: str, status_code: int, body: bytes) -> None:
    with Session(engine) as session:
        row = session.get(AppliedOp, op_id)
        if row is None:
            return
        row.status_code, row.body = status_code, body.decode("utf-8", "replace")
        session.add(row)
        session.commit()


def prune(session: Session, now: datetime | None = None) -> None:
    """Drop op-IDs older than 30 days; no outbox keeps an op that long."""
    cutoff = (now or datetime.now(UTC)) - KEEP
    session.exec(delete(AppliedOp).where(AppliedOp.created_at < cutoff))  # type: ignore[call-overload]
    session.commit()


class OpIdMiddleware:
    """Replay the stored answer for an op-ID already applied (pure ASGI)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in WRITE_METHODS or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        op_id = Headers(scope=scope).get(HEADER)
        if op_id is None:
            await self.app(scope, receive, send)
            return
        if not _VALID.match(op_id):
            await JSONResponse({"detail": "Ungültige Op-ID."}, status_code=400)(scope, receive, send)
            return

        stored = await run_in_threadpool(_lookup, op_id)
        if stored is not None:
            if stored.status_code is None:
                # TODO(ANNahme): applied, but the server stopped before it could keep
                # the answer; the phone shows it as failed ("bitte prüfen").
                response: Response = JSONResponse(
                    {"detail": "Diese Änderung ist schon übernommen, die Antwort ging verloren – bitte prüfen."},
                    status_code=409,
                )
            else:
                response = Response(stored.body or b"", status_code=stored.status_code, media_type="application/json")
            await response(scope, receive, send)
            return

        op = {"id": op_id, "recorded": False}
        status = 500
        chunks: list[bytes] = []

        async def capture(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))
            await send(message)

        token = _current.set(op)
        try:
            await self.app(scope, receive, capture)
        finally:
            _current.reset(token)
        if op["recorded"]:
            await run_in_threadpool(_store, op_id, status, b"".join(chunks))
