"""
tests/test_ws_events_endpoint.py — اختبارات نقطة نهاية WebSocket (/ws/events).

التحقق من السلوك الأساسي للوحة التحكم اللحظية:
- إرسال رسالة ping نصية JSON يعود برسالة ack تحتوي الرسالة الأصلية.
- البث (broadcast) يصل إلى جميع العملاء المتصلين في آن واحد.

ملاحظة تنفيذية: العميل منشور على مستوى الوحدة (module-scoped) لضمان أن جميع
الاتصالات تعمل على حلقة أحداث (event loop) واحدة مشتركة — مدير ws_manager هو
مثيل عام يملك asyncio.Lock واحدًا يرتبط بأول حلقة أحداث تستخدمه، واستخدام حلقات
متعددة عبر عملاء TestClient منفصلين قد يرفع "bound to a different event loop".
"""
from __future__ import annotations

import asyncio
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.ws_manager import ws_manager


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    """عميل اختبار واحد للوحدة بأكملها (حلقة أحداث مشتركة لكل اتصالات WebSocket)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True, scope="module")
def _reset_ws_manager_state() -> Iterator[None]:
    """تصفير حالة المدير العام ws_manager قبل الوحدة وبعدها.

    إجراء وقائي اختباري فقط (دون تعديل مصدر التطبيق): قفل جديد غير مرتبط بأي حلقة
    أحداث سابقة، وقائمة اتصالات فارغة — لتفادي تلوث الحالة بين وحدات الاختبار.
    """
    ws_manager._active_connections.clear()
    ws_manager._lock = asyncio.Lock()
    yield
    ws_manager._active_connections.clear()


# ─── الاختبارات ─────────────────────────────────────────────────────────────
def test_ws_ping_receives_ack(client: TestClient) -> None:
    """إرسال ping عبر WebSocket يعود برسالة ack تحتوي الرسالة الأصلية في data.received."""
    sent = '{"type":"ping"}'
    with client.websocket_connect("/ws/events") as ws:
        ws.send_text(sent)
        message = ws.receive_json()
    assert message["type"] == "ack", (
        f"نوع الرسالة المتوقع ack لكن الواقع: {message.get('type')}"
    )
    assert message["data"]["received"] == sent, (
        f"data.received المتوقع {sent!r} لكن الواقع: {message.get('data', {}).get('received')!r}"
    )


def test_ws_broadcast_reaches_two_clients(client: TestClient) -> None:
    """البث الناتج عن رسالة أحد العملاء يصل إلى العميلين المتصلين معًا (سياقات متداخلة)."""
    sent = '{"type":"ping"}'
    with client.websocket_connect("/ws/events") as ws1:
        with client.websocket_connect("/ws/events") as ws2:
            ws1.send_text(sent)
            first = ws1.receive_json()
            second = ws2.receive_json()
    assert first["type"] == "ack", (
        f"العميل الأول تلقى نوعًا غير متوقع: {first.get('type')}"
    )
    assert second["type"] == "ack", (
        f"العميل الثاني تلقى نوعًا غير متوقع: {second.get('type')}"
    )
    assert first["data"]["received"] == sent
    assert second["data"]["received"] == sent
