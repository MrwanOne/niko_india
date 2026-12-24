"""
src/services/dashboard_bridge.py — جسر أحداث السوكت اللحظية إلى لوحة التحكم (M2.4)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
جسر إرسال غير متزامن (Fire-and-Forget) ينقل أحداث السوكت اللحظية من عملية
المنسق (Coordinator) إلى عملية لوحة التحكم (FastAPI) عبر نقطة النهاية
POST /api/events/publish التي تبثها بدورها إلى WebSocket (/ws/events) و SSE.

الميزات:
  • طابور آمن للخيوط (queue.Queue) — لا يحجب المتصل ولا يرفع استثناءات أبداً.
  • إسقاط الأقدم (Drop-Oldest) عند امتلاء الطابور بدلاً من تراكم الازدحام.
  • حلقة إرسال خلفية عبر httpx.AsyncClient مع تسجيل تحذيرات بمعدل محدود.
  • عدادات إحصائية بسيطة (منشور / مسقط / مُرسل / فاشل) عبر stats().
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import queue
import time
from typing import Any, Optional

try:
    import httpx
except ImportError:
    httpx = None

from src.utils.logger import logger

# عنصر إنهاء يُحقن في الطابور لإيقاظ حلقة الخلفية عند الإغلاق
_SENTINEL: Optional[tuple[str, dict[str, Any]]] = None


class DashboardEventBridge:
    """جسر إرسال أحداث لوحة التحكم عبر HTTP POST من عملية المنسق."""

    def __init__(
        self,
        url: str = "http://127.0.0.1:5050/api/events/publish",
        enabled: bool = False,
        max_queue: int = 500,
        timeout: float = 2.0,
    ) -> None:
        self.url = url
        self.enabled = bool(enabled)
        self.timeout = float(timeout)

        self._queue: "queue.Queue[Optional[tuple[str, dict[str, Any]]]]" = queue.Queue(
            maxsize=max(1, int(max_queue))
        )
        self._worker_task: Optional[asyncio.Task[None]] = None
        self._running = False

        # عدادات الإحصائيات
        self._published = 0
        self._dropped = 0
        self._sent = 0
        self._failed = 0

        # تقييد تسجيل التحذيرات (مرة واحدة كل 30 ثانية كحد أقصى)
        self._warn_interval_s: float = 30.0
        self._last_warn_ts: float = 0.0

    # ── النشر من أي خيط (Thread-Safe / Non-Blocking / Never Raises) ──────────

    def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """إدراج حدث في الطابور دون حجب المتصل ودون رفع أي استثناء."""
        if not self.enabled:
            return

        item = (str(event_type), data)
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            # الطابور ممتلئ: إسقاط الحدث الأقدم (Drop-Oldest) وإعادة المحاولة
            try:
                self._queue.get_nowait()
                self._dropped += 1
                self._queue.put_nowait(item)
            except (queue.Empty, queue.Full):
                self._dropped += 1
                return
        self._published += 1

    # ── دورة الحياة (start / close) ──────────────────────────────────────────

    async def start(self) -> None:
        """بدء مهمة الخلفية لنشر الأحداث إلى لوحة التحكم."""
        if not self.enabled:
            logger.debug("DashboardEventBridge: الجسر معطل — لن تُبث أحداث لوحة التحكم")
            return

        if self._running:
            return

        self._purge_stale_sentinels()
        self._running = True
        self._worker_task = asyncio.create_task(self._worker(), name="dashboard-bridge-worker")
        logger.info("DashboardEventBridge: انطلق جسر أحداث لوحة التحكم", url=self.url)

    async def close(self) -> None:
        """إيقاف مهمة الخلفية وتحرير الموارد بأمان (Graceful Stop)."""
        self._running = False
        self._wakeup_worker()

        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.debug("DashboardEventBridge: خطأ أثناء إيقاف مهمة الخلفية", error=str(e))
            self._worker_task = None

    # ── الإحصائيات ────────────────────────────────────────────────────────────

    def stats(self) -> dict[str, int]:
        """إرجاع عدادات الجسر: منشور، مسقط، مُرسل، فاشل."""
        return {
            "published": self._published,
            "dropped": self._dropped,
            "sent": self._sent,
            "failed": self._failed,
        }

    # ── الأدوات الداخلية ──────────────────────────────────────────────────────

    def _wakeup_worker(self) -> None:
        """حقن عنصر إنهاء لإيقاظ الحلقة العالقة على queue.get."""
        try:
            self._queue.put_nowait(_SENTINEL)
        except queue.Full:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(_SENTINEL)
            except (queue.Empty, queue.Full):
                pass

    def _purge_stale_sentinels(self) -> None:
        """تنظيف عناصر الإنهاء القديمة المتبقية قبل إطلاق حلقة جديدة."""
        kept: list[tuple[str, dict[str, Any]]] = []
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            if item is not None:
                kept.append(item)
        for item in kept:
            self._queue.put_nowait(item)

    def _warn_rate_limited(self, message: str, **kwargs: Any) -> None:
        """تسجيل تحذير بمعدل محدود (مرة واحدة كل 30 ثانية كحد أقصى)."""
        now = time.monotonic()
        if (now - self._last_warn_ts) < self._warn_interval_s:
            return
        self._last_warn_ts = now
        logger.warning(message, **kwargs)

    async def _worker(self) -> None:
        """حلقة استهلاك الأحداث من الطابور ونشرها إلى لوحة التحكم عبر HTTP POST."""
        if httpx is None:
            return
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                while True:
                    # سحب الطابور في خيط منفصل لتفادي حجب حلقة الأحداث
                    item = await asyncio.to_thread(self._queue.get)
                    if item is None:  # عنصر الإنهاء
                        break

                    event_type, data = item
                    try:
                        resp = await client.post(self.url, json={"type": event_type, "data": data})
                        if resp.status_code < 400:
                            self._sent += 1
                        else:
                            raise RuntimeError(f"HTTP {resp.status_code}")
                    except asyncio.CancelledError:
                        raise
                    except Exception as e:
                        self._failed += 1
                        self._warn_rate_limited(
                            "DashboardEventBridge: تعذر نشر حدث إلى لوحة التحكم",
                            event_type=event_type,
                            error=str(e),
                        )
        except asyncio.CancelledError:
            pass
