"""In-process hub for live page updates and presence ("who is viewing / editing this page").

One WebSocket per browser tab. A connection watches at most one article at a time, in a mode of
"viewing" or "editing". Services call :func:`publish_article_event` after they commit; the event is
delivered on the server's event loop, so it is safe to call from FastAPI's worker threads.

The hub keeps its state in memory, which suits a single backend process (how this project runs).
Behind several processes or servers, replace it with a shared broker (for example Redis pub/sub) so
every process sees every event. Nothing here is stored in the browser: page content always comes
from the database, and the hub only tells clients that a newer saved version exists.
"""

from __future__ import annotations

import asyncio
import itertools
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import WebSocket

from app.core.logging_config import get_logger
from app.core.permissions import is_contributor
from app.models.enums import ArticleStatus, UserRole

logger = get_logger(__name__)

Mode = Literal["viewing", "editing"]
_ids = itertools.count(1)


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    user_id: int
    name: str
    role: UserRole
    id: int = field(default_factory=lambda: next(_ids))
    article_id: int | None = None
    mode: Mode = "viewing"

    def can_see(self, status: ArticleStatus) -> bool:
        """Mirrors ArticleService.visible_statuses: viewers only see published articles."""
        return is_contributor(self.role) or status == ArticleStatus.PUBLISHED


class LiveHub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._connections: set[Connection] = set()

    # ------------------------------------------------------------------ lifecycle
    def bind_loop(self, loop: asyncio.AbstractEventLoop | None) -> None:
        self._loop = loop

    def add(self, conn: Connection) -> None:
        self._connections.add(conn)

    async def remove(self, conn: Connection) -> None:
        self._connections.discard(conn)
        if conn.article_id is not None:
            article_id, conn.article_id = conn.article_id, None
            await self._broadcast_presence(article_id)

    async def watch(self, conn: Connection, article_id: int, mode: Mode) -> None:
        previous = conn.article_id
        conn.article_id, conn.mode = article_id, mode
        if previous is not None and previous != article_id:
            await self._broadcast_presence(previous)
        await self._broadcast_presence(article_id)

    async def unwatch(self, conn: Connection) -> None:
        if conn.article_id is not None:
            article_id, conn.article_id = conn.article_id, None
            await self._broadcast_presence(article_id)

    # ------------------------------------------------------------------ presence
    def presence(self, article_id: int) -> list[dict[str, Any]]:
        """One entry per user (a user with two tabs appears once; editing wins over viewing)."""
        people: dict[int, dict[str, Any]] = {}
        for conn in self._connections:
            if conn.article_id != article_id:
                continue
            entry = people.setdefault(conn.user_id, {"id": conn.user_id, "name": conn.name, "mode": conn.mode})
            if conn.mode == "editing":
                entry["mode"] = "editing"
        return sorted(people.values(), key=lambda p: (p["mode"] != "editing", p["name"].lower()))

    async def _broadcast_presence(self, article_id: int) -> None:
        message = {"type": "presence", "article_id": article_id, "users": self.presence(article_id)}
        await self._send_many([c for c in self._connections if c.article_id == article_id], message)

    # ------------------------------------------------------------------ article events
    async def _deliver_article_event(self, event: dict[str, Any], status: ArticleStatus | None) -> None:
        article_id = event["article_id"]
        watchers = [c for c in self._connections if c.article_id == article_id]
        visible = [c for c in watchers if status is None or c.can_see(status)]
        hidden = [c for c in watchers if c not in visible]
        await self._send_many(visible, event)
        # A viewer whose page left the published state learns only that it is gone, not what changed.
        await self._send_many(hidden, {"type": "article.unavailable", "article_id": article_id})

    def publish_article_event(self, event: dict[str, Any], status: ArticleStatus | None = None) -> None:
        """Thread-safe: schedule delivery on the server loop. A no-op when no loop is running (tests, scripts)."""
        self._schedule(self._deliver_article_event(event, status))
        # Lists elsewhere (home, collections, sidebar) only need to know that this article changed.
        # A brand-new draft is not announced to viewers; updates and deletes are, since they may
        # remove a page a viewer can currently see (the client re-reads through the permission-checked API).
        viewers_too = status is None or status == ArticleStatus.PUBLISHED or event.get("type") != "article.created"
        self.publish_workspace_event(
            {"scope": "articles", "id": event["article_id"], "action": event.get("type", "").split(".")[-1], "by": event.get("by")},
            viewers_too=viewers_too,
        )

    def publish_workspace_event(self, event: dict[str, Any], viewers_too: bool = True) -> None:
        """Tell every connected tab that something changed: {"type": "workspace.changed", "scope", "id", "action", "by"}.

        The message carries no page content, only what kind of thing changed; clients reload it from the API.
        """
        self._schedule(self._deliver_workspace_event({"type": "workspace.changed", **event}, viewers_too))

    async def _deliver_workspace_event(self, message: dict[str, Any], viewers_too: bool) -> None:
        await self._send_many([c for c in self._connections if viewers_too or is_contributor(c.role)], message)

    def _schedule(self, coro: Any) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            coro.close()
            return
        try:
            asyncio.run_coroutine_threadsafe(coro, loop)
        except RuntimeError:  # loop shutting down
            coro.close()

    # ------------------------------------------------------------------ sending
    async def _send_many(self, conns: list[Connection], message: dict[str, Any]) -> None:
        for conn in conns:
            try:
                await conn.websocket.send_json(message)
            except Exception:  # noqa: BLE001 - a dead socket must not stop delivery to the others
                logger.debug("Dropping live connection %s after a failed send", conn.id)
                self._connections.discard(conn)

    async def close_all(self) -> None:
        """Close every socket (code 1012: service restart) so clients reconnect after a restart."""
        for conn in list(self._connections):
            try:
                await conn.websocket.close(code=1012)
            except Exception:  # noqa: BLE001
                pass
        self._connections.clear()

    @property
    def connection_count(self) -> int:
        return len(self._connections)


hub = LiveHub()


def publish_article_event(event: dict[str, Any], status: ArticleStatus | None = None) -> None:
    hub.publish_article_event(event, status)


def publish_collection_event(collection_id: int, action: str, user: Any) -> None:
    """Announce a collection change (created/updated/deleted/articles) to every connected tab."""
    hub.publish_workspace_event(
        {"scope": "collections", "id": collection_id, "action": action, "by": {"id": user.id, "name": user.name}}
    )
