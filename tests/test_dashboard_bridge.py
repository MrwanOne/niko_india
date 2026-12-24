"""
tests/test_dashboard_bridge.py — اختبارات جسر أحداث السوكت مع لوحة FastAPI (P4-6).
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من نقاط نهاية Server-Sent Events (SSE) وبث أحداث الغرف والهدايا للواجهة.
"""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from src.api.main import app, broadcast_dashboard_event
from src.api.routes.logs import _sse_subscribers


class TestDashboardSocketBridge:
    """اختبارات بث أحداث السوكت إلى لوحة التحكم."""

    @pytest.fixture
    def client(self) -> TestClient:
        return TestClient(app)

    def test_publish_event_endpoint(self, client: TestClient) -> None:
        """اختبار نشر حدث جديد عبر /api/events/publish."""
        payload = {
            "type": "lucky_bag",
            "data": {"roomId": "2433052", "gold": 500},
        }
        resp = client.post("/api/events/publish", json=payload)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_sse_stream_headers(self, client: TestClient) -> None:
        """اختبار أن /api/events/stream يعيد ترويسات text/event-stream الصحيحة."""
        with client.stream("GET", "/api/events/stream") as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers.get("content-type", "")

    @pytest.mark.anyio
    async def test_broadcast_delivers_to_subscribers(self) -> None:
        """اختبار تسليم البيانات للمشتركين المسجلين في الطابور."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=10)
        _sse_subscribers.append(queue)

        try:
            await broadcast_dashboard_event(
                "seat_update",
                {"seats": [{"orderNo": 1, "isOccupied": True}]},
            )
            payload = queue.get_nowait()
            assert payload["type"] == "seat_update"
            assert payload["data"]["seats"][0]["orderNo"] == 1
        finally:
            if queue in _sse_subscribers:
                _sse_subscribers.remove(queue)
