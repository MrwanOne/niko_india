"""
tests/test_dashboard_bridge_fastapi.py — اختبارات جسر أحداث لوحة التحكم (M2.4)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من نقل أحداث السوكت اللحظية من المنسق إلى لوحة التحكم (FastAPI) عبر
HTTP POST دون حجب المتصل، مع إسقاط آمن عند امتلاء الطابور وعدادات دقيقة.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.services.dashboard_bridge import DashboardEventBridge


async def _wait_until(predicate: Callable[[], bool], timeout: float = 2.0) -> None:
    """انتظار تحقق شرط حتى مهلة قصوى (لتفادي التوقفات العشوائية في الاختبارات)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() > deadline:
            raise TimeoutError("انتهت مهلة انتظار جسر لوحة التحكم")
        await asyncio.sleep(0.01)


class TestDashboardEventBridgePublish:
    """اختبارات النشر الفوري في الطابور."""

    def test_publish_enqueues_without_blocking(self) -> None:
        """التحقق من إدراج الحدث في الطابور فوراً دون حجب أو استثناءات."""
        bridge = DashboardEventBridge(enabled=True, max_queue=10)

        bridge.publish("pocket_add", {"roomId": 1, "gold": 100})

        assert bridge._queue.qsize() == 1
        assert bridge.stats()["published"] == 1
        assert bridge.stats()["dropped"] == 0

    def test_publish_fifo_order_preserved(self) -> None:
        """التحقق من الحفاظ على ترتيب الأحداث الواردة (FIFO)."""
        bridge = DashboardEventBridge(enabled=True, max_queue=5)

        bridge.publish("pocket_add", {"n": 1})
        bridge.publish("rain_result", {"n": 2})

        first = bridge._queue.get_nowait()
        second = bridge._queue.get_nowait()
        assert first == ("pocket_add", {"n": 1})
        assert second == ("rain_result", {"n": 2})


class TestDashboardEventBridgeDisabled:
    """اختبارات الجسر المعطل."""

    @pytest.mark.anyio
    async def test_disabled_bridge_does_nothing(self) -> None:
        """التحقق من أن الجسر المعطل لا يشغّل مهمة خلفية ولا ينشر أي شيء."""
        mock_post = AsyncMock(return_value=httpx.Response(200))

        with patch("httpx.AsyncClient.post", mock_post):
            bridge = DashboardEventBridge(enabled=False)
            await bridge.start()
            bridge.publish("pocket_add", {"roomId": 1})

            assert bridge._worker_task is None
            assert bridge._queue.qsize() == 0
            assert bridge.stats() == {"published": 0, "dropped": 0, "sent": 0, "failed": 0}

        mock_post.assert_not_awaited()


class TestDashboardEventBridgeWorker:
    """اختبارات حلقة الإرسال الخلفية."""

    @pytest.mark.anyio
    async def test_worker_posts_correct_json(self) -> None:
        """التحقق من إرسال الحدث بصيغة JSON صحيحة إلى نقطة النهاية."""
        bridge = DashboardEventBridge(
            url="http://test-server/api/events/publish", enabled=True
        )
        mock_post = AsyncMock(return_value=httpx.Response(200))

        with patch("httpx.AsyncClient.post", mock_post):
            await bridge.start()
            bridge.publish("rain_result", {"roomId": 42, "totalGold": 9000})
            await _wait_until(lambda: bridge.stats()["sent"] >= 1)
            await bridge.close()

        assert mock_post.await_count == 1
        args, kwargs = mock_post.call_args
        assert args[0] == "http://test-server/api/events/publish"
        assert kwargs["json"] == {
            "type": "rain_result",
            "data": {"roomId": 42, "totalGold": 9000},
        }

    @pytest.mark.anyio
    async def test_worker_continues_after_failure(self) -> None:
        """التحقق من استمرار الحلقة بعد فشل الإرسال (رسالة تحذير محدودة + عداد فاشل)."""
        bridge = DashboardEventBridge(enabled=True)
        mock_post = AsyncMock(
            side_effect=[RuntimeError("connection refused"), httpx.Response(200)]
        )

        with patch("httpx.AsyncClient.post", mock_post):
            await bridge.start()
            bridge.publish("pocket_end", {"roomId": 7})
            bridge.publish("pocket_end", {"roomId": 8})
            await _wait_until(lambda: bridge.stats()["sent"] >= 1)
            await bridge.close()

        stats = bridge.stats()
        assert stats["failed"] == 1
        assert stats["sent"] == 1


class TestDashboardEventBridgeOverflow:
    """اختبارات امتلاء الطابور."""

    def test_queue_overflow_drops_oldest_without_raising(self) -> None:
        """التحقق من إسقاط الأقدم بصمت عند امتلاء الطابور دون أي استثناء."""
        bridge = DashboardEventBridge(enabled=True, max_queue=2)

        bridge.publish("pocket_add", {"n": 1})
        bridge.publish("pocket_add", {"n": 2})
        bridge.publish("pocket_add", {"n": 3})  # يُسقط الأقدم (n=1) بصمت

        assert bridge._queue.qsize() == 2
        assert bridge._queue.get_nowait() == ("pocket_add", {"n": 2})
        assert bridge._queue.get_nowait() == ("pocket_add", {"n": 3})


class TestDashboardEventBridgeStats:
    """اختبارات العدادات الإحصائية."""

    @pytest.mark.anyio
    async def test_stats_counters_correct(self) -> None:
        """التحقق من دقة عدادات stats() بعد دورة نشر كاملة مع إسقاط واحد."""
        bridge = DashboardEventBridge(enabled=True, max_queue=1)
        mock_post = AsyncMock(return_value=httpx.Response(200))

        with patch("httpx.AsyncClient.post", mock_post):
            await bridge.start()
            bridge.publish("pocket_add", {"n": 1})
            bridge.publish("pocket_add", {"n": 2})  # يمتلئ الطابور → إسقاط الأقدم
            await _wait_until(lambda: bridge.stats()["sent"] >= 1)
            bridge.publish("pocket_add", {"n": 3})
            await _wait_until(lambda: bridge.stats()["sent"] >= 2)
            await bridge.close()

        stats: dict[str, Any] = bridge.stats()
        assert stats["published"] == 3
        assert stats["dropped"] == 1
        assert stats["sent"] == 2
        assert stats["failed"] == 0
        assert set(stats.keys()) == {"published", "dropped", "sent", "failed"}
