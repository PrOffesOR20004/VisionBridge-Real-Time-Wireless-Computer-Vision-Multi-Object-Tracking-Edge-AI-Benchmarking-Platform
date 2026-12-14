"""WebSocket WebRTC signaling relay with strict role authentication and session cleanup."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

ALLOWED_HOST_TYPES = frozenset({"answer", "ice", "command", "bye", "ping"})
ALLOWED_PHONE_TYPES = frozenset({"offer", "ice", "camera-info", "bye", "ping"})


@dataclass
class _RoomSockets:
    host: WebSocket | None = None
    phone: WebSocket | None = None
    host_queue: list[dict[str, Any]] = field(default_factory=list)
    phone_queue: list[dict[str, Any]] = field(default_factory=list)


class SignalingManager:
    """Manages WebRTC signaling channels between laptop (host) and phone (camera)."""

    def __init__(self) -> None:
        self._rooms: dict[str, _RoomSockets] = {}

    def _get_room(self, session_id: str) -> _RoomSockets:
        if session_id not in self._rooms:
            self._rooms[session_id] = _RoomSockets()
        return self._rooms[session_id]

    async def connect(self, session_id: str, role: str, websocket: WebSocket) -> None:
        await websocket.accept()
        room = self._get_room(session_id)

        if role == "host":
            if room.host is not None:
                try:
                    await room.host.close(code=1000, reason="Replaced by new host connection")
                except Exception:
                    pass
            room.host = websocket
            # Flush queued messages from phone
            for msg in room.host_queue:
                await self._safe_send(websocket, msg)
            room.host_queue.clear()
            if room.phone is not None:
                await self._safe_send(room.phone, {"type": "peer-joined", "role": "host"})
                await self._safe_send(room.host, {"type": "peer-joined", "role": "phone"})
        elif role == "phone":
            if room.phone is not None:
                try:
                    await room.phone.close(code=1000, reason="Replaced by new phone connection")
                except Exception:
                    pass
            room.phone = websocket
            for msg in room.phone_queue:
                await self._safe_send(websocket, msg)
            room.phone_queue.clear()
            if room.host is not None:
                await self._safe_send(room.host, {"type": "peer-joined", "role": "phone"})
                await self._safe_send(room.phone, {"type": "peer-joined", "role": "host"})

    async def disconnect(self, session_id: str, role: str, websocket: WebSocket) -> None:
        room = self._rooms.get(session_id)
        if room is None:
            return

        if role == "host" and room.host is websocket:
            room.host = None
            if room.phone is not None:
                await self._safe_send(room.phone, {"type": "peer-left", "role": "host"})
        elif role == "phone" and room.phone is websocket:
            room.phone = None
            if room.host is not None:
                await self._safe_send(room.host, {"type": "peer-left", "role": "phone"})

        if room.host is None and room.phone is None:
            self._rooms.pop(session_id, None)

    async def relay(self, session_id: str, sender_role: str, message: dict[str, Any]) -> bool:
        msg_type = str(message.get("type", ""))
        if sender_role == "host":
            if msg_type not in ALLOWED_HOST_TYPES:
                return False
        elif sender_role == "phone":
            if msg_type not in ALLOWED_PHONE_TYPES:
                return False
        else:
            return False

        room = self._rooms.get(session_id)
        if room is None:
            return False

        if msg_type == "ping":
            sender_ws = room.host if sender_role == "host" else room.phone
            if sender_ws is not None:
                await self._safe_send(sender_ws, {"type": "pong"})
            return True

        target_ws = room.phone if sender_role == "host" else room.host
        target_queue = room.phone_queue if sender_role == "host" else room.host_queue

        payload = {**message, "from": sender_role}
        if target_ws is not None:
            await self._safe_send(target_ws, payload)
        else:
            if len(target_queue) < 64:
                target_queue.append(payload)
        return True

    async def close_session(self, session_id: str) -> None:
        room = self._rooms.pop(session_id, None)
        if room is None:
            return
        for ws in (room.host, room.phone):
            if ws is not None:
                try:
                    await ws.send_json({"type": "session-closed"})
                    await ws.close(code=1000, reason="Session terminated")
                except Exception:
                    pass

    @staticmethod
    async def _safe_send(ws: WebSocket, payload: dict[str, Any]) -> None:
        try:
            await ws.send_json(payload)
        except Exception:
            logger.debug("Failed to send signaling payload to websocket", exc_info=True)
