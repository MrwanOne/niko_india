"""
src/api/ws_manager.py — مدير اتصالات WebSocket للوحة التحكم اللحظية

يدير المشتركون في قنوات الأحداث اللحظية ويبث الرسائل لجميع العملاء المتصلين.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Set

from src.utils.logger import logger


class WebSocketManager:
    """
    manages WebSocket connections and broadcasts events to all subscribers.
    """

    def __init__(self) -> None:
        self._active_connections: Set[Any] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: Any) -> None:
        """تسجيل اتصال WebSocket جديد."""
        await websocket.accept()
        async with self._lock:
            self._active_connections.add(websocket)
        logger.info(
            "WebSocket connected",
            total_connections=len(self._active_connections),
        )

    async def disconnect(self, websocket: Any) -> None:
        """إزالة اتصال WebSocket عند fclose."""
        async with self._lock:
            self._active_connections.discard(websocket)
        logger.info(
            "WebSocket disconnected",
            total_connections=len(self._active_connections),
        )

    async def broadcast(self, message: Dict[str, Any]) -> None:
        """بث رسالة لجميع الاتصالات النشطة."""
        if not self._active_connections:
            return

        payload = json.dumps(message, ensure_ascii=False)
        dead: Set[Any] = set()

        async with self._lock:
            connections = list(self._active_connections)

        for ws in connections:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._active_connections.discard(ws)

    async def broadcast_event(self, event_type: str, data: Any) -> None:
        """بث حدث منظم للوحة التحكم."""
        await self.broadcast({
            "type": event_type,
            "data": data,
            "timestamp": __import__("time").time(),
        })

    @property
    def connection_count(self) -> int:
        return len(self._active_connections)


# instance عامة تُستخدم في جميع أنحاء التطبيق
ws_manager = WebSocketManager()
