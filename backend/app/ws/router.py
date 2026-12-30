"""Admin-only WebSocket connection manager and WS /api/v1/ws/alerts route.

Contract (docs/API_CONTRACT.md Section 5.4):
- Separate from REST endpoints.
- Server-to-client push only.
- Validates HttpOnly session cookie during handshake; closes with 1008 if
  unauthenticated, revoked, expired, suspended, or non-admin.
- Every envelope includes explicit `simulated` boolean.
"""

from __future__ import annotations

import asyncio
from datetime import timezone
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_token, utc_now
from app.db.models import UserRole, UserSession, UserStatus
from app.db.session import get_session_factory

router = APIRouter(tags=["websocket"])


class AlertsConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast(self, event_type: str, payload: dict[str, Any], *, simulated: bool = False) -> None:
        envelope = {
            "type": event_type,
            "timestamp": utc_now().isoformat(),
            "simulated": simulated,
            "payload": payload,
        }
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(envelope)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)

    def broadcast_sync(self, event_type: str, payload: dict[str, Any], *, simulated: bool = False) -> None:
        if not self._connections:
            return
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event_type, payload, simulated=simulated))
        except RuntimeError:
            # No active event loop (e.g., synchronous worker context).
            pass


alerts_manager = AlertsConnectionManager()


def _as_utc(dt):
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _authenticate_admin_cookie(raw_token: str | None) -> bool:
    if not raw_token:
        return False
    session_factory = get_session_factory()
    with session_factory() as db:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
        )
        if session is None or session.revoked_at is not None:
            return False
        if _as_utc(session.expires_at) <= utc_now():
            return False
        user = session.user
        if user.status == UserStatus.SUSPENDED:
            return False
        return user.role.name == UserRole.ADMIN


@router.websocket("/api/v1/ws/alerts")
async def alerts_websocket(websocket: WebSocket) -> None:
    settings = get_settings()
    raw_token = websocket.cookies.get(settings.session_cookie_name)
    if not _authenticate_admin_cookie(raw_token):
        await websocket.close(code=1008)
        return

    await alerts_manager.connect(websocket)
    try:
        while True:
            # Server-to-client push only; discard any unsolicited client frames safely.
            await websocket.receive_text()
    except WebSocketDisconnect:
        alerts_manager.disconnect(websocket)
    except Exception:
        alerts_manager.disconnect(websocket)
