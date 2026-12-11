"""WebSocket endpoint for live page updates and presence.

Protocol (JSON messages):

    client -> {"type": "auth", "token": "<access token>"}        first message, within 10 seconds
    server -> {"type": "ready", "user": {"id", "name"}}
    client -> {"type": "watch", "article_id": 7, "mode": "viewing" | "editing"}
    server -> {"type": "watching", "article_id", "version_count", "updated_at"}
    server -> {"type": "presence", "article_id", "users": [{"id", "name", "mode"}]}
    server -> {"type": "article.updated", "article_id", "version_count", "updated_at", "title", "status", "by"}
    server -> {"type": "article.deleted" | "article.unavailable", "article_id"}
    client -> {"type": "unwatch"} | {"type": "ping"}      server -> {"type": "pong"}
    server -> {"type": "error", "code", "message"}

The token travels inside the socket, never in the URL, so it does not end up in access logs.
Close codes: 4401 = sign in again (missing, invalid or expired token), 1012 = server restarting.
"""

import asyncio
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.auth.jwt_handler import decode_access_token
from app.core.exceptions import AppException
from app.core.logging_config import get_logger
from app.database.session import SessionLocal
from app.realtime.hub import Connection, hub
from app.repositories.user_repository import UserRepository
from app.services.article_service import ArticleService

router = APIRouter(tags=["Live"])
logger = get_logger(__name__)

AUTH_TIMEOUT_SECONDS = 10
CLOSE_AUTH = 4401


def _authenticate(token: str) -> tuple[Any, float]:
    """Return (user, token expiry as a unix time). Raises AppException when the token is bad."""
    payload = decode_access_token(token)
    with SessionLocal() as db:
        user = UserRepository(db).get_by_id(int(payload.get("sub", 0)))
        if user is None:
            raise AppException("User account no longer exists")
        db.expunge(user)
    return user, float(payload.get("exp", 0))


def _load_visible(article_id: int, user: Any) -> dict[str, Any]:
    with SessionLocal() as db:
        article = ArticleService(db).get_visible_article(article_id, user)
        if article.is_deleted:
            raise AppException("Article not found")
        return {
            "article_id": article.id,
            "version_count": article.version_count,
            "updated_at": article.updated_at.isoformat() if article.updated_at else None,
        }


@router.websocket("/live")
async def live(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
        if not isinstance(first, dict) or first.get("type") != "auth" or not isinstance(first.get("token"), str):
            raise AppException("Expected an auth message")
        user, expires_at = await run_in_threadpool(_authenticate, first["token"])
    except (asyncio.TimeoutError, AppException, ValueError, TypeError, WebSocketDisconnect):
        try:
            await websocket.send_json({"type": "error", "code": "auth", "message": "Please sign in again."})
            await websocket.close(code=CLOSE_AUTH)
        except Exception:  # noqa: BLE001 - the client may already be gone
            pass
        return

    conn = Connection(websocket=websocket, user_id=user.id, name=user.name, role=user.role)
    hub.add(conn)
    await websocket.send_json({"type": "ready", "user": {"id": user.id, "name": user.name}})
    try:
        while True:
            message = await websocket.receive_json()
            if not isinstance(message, dict):
                continue
            kind = message.get("type")
            if kind == "ping":
                await websocket.send_json({"type": "pong"})
            elif kind == "auth" and isinstance(message.get("token"), str):
                # The browser refreshed its access token: extend this connection's lifetime.
                try:
                    fresh, expires_at = await run_in_threadpool(_authenticate, message["token"])
                    if fresh.id != user.id:
                        raise AppException("Token belongs to another user")
                    user, conn.role = fresh, fresh.role
                except AppException:
                    break
            elif kind == "watch":
                if time.time() >= expires_at:
                    await websocket.send_json({"type": "error", "code": "auth", "message": "Session expired."})
                    await websocket.close(code=CLOSE_AUTH)
                    break
                try:
                    article_id = int(message.get("article_id"))
                except (TypeError, ValueError):
                    continue
                mode = "editing" if message.get("mode") == "editing" else "viewing"
                try:
                    state = await run_in_threadpool(_load_visible, article_id, user)
                except AppException:
                    await websocket.send_json(
                        {"type": "error", "code": "not_found", "message": "This page is not available."}
                    )
                    continue
                await websocket.send_json({"type": "watching", **state})
                await hub.watch(conn, article_id, mode)
            elif kind == "unwatch":
                await hub.unwatch(conn)
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - bad frames end this connection only
        logger.debug("Live connection %s closed after an unexpected message", conn.id, exc_info=True)
    finally:
        await hub.remove(conn)
