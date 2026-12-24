"""
tests/test_ws_manager.py — اختبارات مدير WebSocket للوحة التحكم (src/api/ws_manager.py).
"""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.api.ws_manager import WebSocketManager, ws_manager


@pytest.fixture
def manager() -> WebSocketManager:
    return WebSocketManager()


class _FakeWebSocket:
    """اتصال WebSocket وهمي للتسجيل فقط (لا يتم فتحtrue socket)."""

    def __init__(self) -> None:
        self.accepted = False
        self.sent: list[str] = []
        self.closed = False

    async def accept(self) -> None:
        self.accepted = True

    async def send_text(self, message: str) -> None:
        self.sent.append(message)

    async def close(self) -> None:
        self.closed = True


@pytest.mark.anyio
async def test_ws_connect_and_disconnect(manager: WebSocketManager) -> None:
    ws = _FakeWebSocket()
    await manager.connect(ws)
    assert ws.accepted is True
    assert manager.connection_count == 1

    await manager.disconnect(ws)
    assert manager.connection_count == 0


@pytest.mark.anyio
async def test_ws_broadcast_delivers_to_all(manager: WebSocketManager) -> None:
    ws1 = _FakeWebSocket()
    ws2 = _FakeWebSocket()
    await manager.connect(ws1)
    await manager.connect(ws2)

    await manager.broadcast_event("room_event", {"roomId": "2433052", "gold": 500})

    import json

    assert len(ws1.sent) == 1
    assert len(ws2.sent) == 1
    payload1 = json.loads(ws1.sent[0])
    payload2 = json.loads(ws2.sent[0])
    assert payload1["type"] == "room_event"
    assert payload1["data"]["roomId"] == "2433052"
    assert payload2["type"] == "room_event"


@pytest.mark.anyio
async def test_ws_broadcast_removes_dead_connections(manager: WebSocketManager) -> None:
    ws1 = _FakeWebSocket()
    ws2 = _FakeWebSocket()

    # ws2 يفشل عند الإرسال
    async def _fail(_: str) -> None:
        raise ConnectionResetError("قطع الاتصال")

    ws2.send_text = _fail  # type: ignore[method-assign]

    await manager.connect(ws1)
    await manager.connect(ws2)

    await manager.broadcast({"type": "test", "data": {}})

    assert manager.connection_count == 1
    assert ws1 in manager._active_connections
    assert ws2 not in manager._active_connections


def test_ws_manager_singleton() -> None:
    """المدير العام ws_manager هو مثيل واحد يُستخدم في التطبيق."""
    assert ws_manager is not None
    assert isinstance(ws_manager, WebSocketManager)
