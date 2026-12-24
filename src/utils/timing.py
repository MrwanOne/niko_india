"""
src/utils/timing.py
مؤقت الميلي-ثانية الدقيق (PrecisionTimer) الموجه بـ Δt و RTT (Phase 3 — P3-2).
يحسب لحظة إطلاق الطلب بدقة متناهية لضمان وصوله إلى السيرفر في اللحظة الأولى لفتح الحقيبة.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any, Optional

from config.settings import get
from src.utils.clock_sync import clock_sync
from src.utils.logger import logger


class PrecisionTimer:
    """
    مؤقت متقدم لاقتناص الحقائب بدقة ميلي-ثانية:
    1. يستغل clock_sync لمزامنة فارق الوقت مع السيرفر (Δt).
    2. يقيس زمن رحلة الشبكة الذهاب والإياب (RTT) لتعويض تأخير النقل (RTT / 2).
    3. يضيف هامش أمان طفيف (offset_ms) لمنع استباق ساعة السيرفر (الخطأ 3015200).
    4. يعتمد مرحلتين للانتظار:
       - مرحلة خاملة عبر asyncio.sleep لتحرير حلقة الأحداث (Event Loop).
       - مرحلة دقيقة للميلي-ثواني المتبقية قبل إطلاق الطلب.
    """

    _instance: Optional["PrecisionTimer"] = None

    def __init__(
        self,
        offset_ms: Optional[float] = None,
        rtt_sample_size: Optional[int] = None,
        default_rtt_s: float = 0.150,
    ) -> None:
        self.offset_ms = float(offset_ms if offset_ms is not None else get("timing.offset_ms", 50.0))
        sample_size = int(rtt_sample_size if rtt_sample_size is not None else get("timing.rtt_sample_size", 10))
        self.default_rtt_s = default_rtt_s

        self._rtt_samples: deque[float] = deque(maxlen=sample_size)
        self._lock = asyncio.Lock()

    @classmethod
    def get_default(cls) -> "PrecisionTimer":
        """الحصول على كائن افتراضي مشترك."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── تسجيل وقياس RTT ───────────────────────────────────────────────────────

    def record_rtt(self, rtt_seconds: float) -> None:
        """
        تسجيل عينة زمن استجابة للطلب (RTT).
        يتم تحديد النطاق المعقول بين 10ms و 3.0s لاستبعاد الانقطاعات الشاذة.
        """
        if 0.010 <= rtt_seconds <= 3.0:
            self._rtt_samples.append(rtt_seconds)

    def get_estimated_rtt(self) -> float:
        """تقدير RTT المتوسط الحالي بناءً على آخر العينات المسجلة."""
        if not self._rtt_samples:
            return self.default_rtt_s
        return sum(self._rtt_samples) / len(self._rtt_samples)

    # ── حساب التأخير والإطلاق الدقيق ──────────────────────────────────────────

    def calculate_fire_delay(
        self,
        open_in_seconds: float,
        fetch_time: Optional[float] = None,
    ) -> float:
        """
        حساب الثواني المتبقية حتى لحظة إطلاق الطلب.

        المعادلة:
            T_remaining = open_in - elapsed_since_fetch
            T_target_fire = T_remaining - (RTT / 2) + (offset_ms / 1000)

        Args:
            open_in_seconds: عداد الثواني للفتح المستلم من السيرفر.
            fetch_time: وقت جلب البيانات محلياً (time.time()) لحساب الوقت المنقضي.
        """
        now = time.time()
        elapsed = (now - fetch_time) if fetch_time is not None else 0.0
        remaining = max(0.0, open_in_seconds - elapsed)

        estimated_rtt = self.get_estimated_rtt()
        one_way_network_delay = estimated_rtt / 2.0
        offset_seconds = self.offset_ms / 1000.0

        # وقت الإطلاق المطلوب بالنسبة للحظة الحالية
        delay = remaining - one_way_network_delay + offset_seconds
        return max(0.0, delay)

    async def wait_until_open(
        self,
        open_in_seconds: float,
        fetch_time: Optional[float] = None,
    ) -> float:
        """
        الانتظار الذكي غير المعطل حتى لحظة الفتح المثالية لإطلاق الطلب.

        Returns:
            الثواني الفعلية التي تم انتظارها.
        """
        start_time = time.time()
        delay = self.calculate_fire_delay(open_in_seconds, fetch_time)

        if delay <= 0.001:
            return 0.0

        # المرحلة الأولى: انتظار خامل عبر asyncio.sleep لتحرير المعالج
        # نترك آخر 15ms للمرحلة الدقيقة
        coarse_sleep = delay - 0.015
        if coarse_sleep > 0.0:
            await asyncio.sleep(coarse_sleep)

        # المرحلة الثانية: دقة عالية في الميلي-ثواني الأخيرة
        target_deadline = start_time + delay
        while time.time() < target_deadline:
            remaining_slice = target_deadline - time.time()
            if remaining_slice > 0.002:
                await asyncio.sleep(0.001)
            else:
                # دوران خفيف جداً لأقل من 2ms لضمان الدقة
                pass

        elapsed = time.time() - start_time
        return elapsed

    # ── التقرير والمراقبة ─────────────────────────────────────────────────────

    def get_timing_report(self) -> dict[str, Any]:
        """تقرير بحالة التوقيت والمزامنة."""
        delta_s = clock_sync.get_delta()
        estimated_rtt = self.get_estimated_rtt()
        return {
            "offset_ms": self.offset_ms,
            "avg_rtt_ms": round(estimated_rtt * 1000, 2),
            "clock_delta_ms": round(delta_s * 1000, 2),
            "clock_state": clock_sync.get_state().value,
            "rtt_samples_count": len(self._rtt_samples),
        }
