"""
tests/test_timing.py
اختبارات وحدة مؤقت الميلي-ثانية الدقيق (Phase 3 — P3-2).
"""

from __future__ import annotations

import time
import pytest

from src.utils.timing import PrecisionTimer


def test_precision_timer_init():
    """التحقق من تهيئة المؤقت وقراءة الإعدادات."""
    timer = PrecisionTimer(offset_ms=60.0, rtt_sample_size=5)
    assert timer.offset_ms == 60.0
    assert timer.get_estimated_rtt() == 0.150  # القيمة الافتراضية عند عدم وجود عينات


def test_precision_timer_record_rtt():
    """التحقق من تسجيل عينات RTT وتجاهل القيم الشاذة."""
    timer = PrecisionTimer(rtt_sample_size=3)

    timer.record_rtt(0.100)
    timer.record_rtt(0.200)
    assert pytest.approx(timer.get_estimated_rtt(), 0.001) == 0.150

    # عينة شاذة جداً (أكبر من 3s) -> يجب تجاهلها
    timer.record_rtt(5.0)
    assert pytest.approx(timer.get_estimated_rtt(), 0.001) == 0.150

    # عينة سالبة أو قريبة جداً من الصفر -> يجب تجاهلها
    timer.record_rtt(0.001)
    assert pytest.approx(timer.get_estimated_rtt(), 0.001) == 0.150

    # عينة صالحة ثالثة
    timer.record_rtt(0.300)
    # العينات الثلاث: [0.100, 0.200, 0.300] -> المتوسط = 0.200
    assert pytest.approx(timer.get_estimated_rtt(), 0.001) == 0.200


def test_calculate_fire_delay():
    """التحقق من حساب مهلة إطلاق الطلب."""
    timer = PrecisionTimer(offset_ms=50.0)  # offset = 0.050s
    timer.record_rtt(0.200)                 # RTT/2 = 0.100s

    # open_in = 10.0s
    # delay = 10.0 - 0.100 + 0.050 = 9.950s
    delay = timer.calculate_fire_delay(open_in_seconds=10.0)
    assert pytest.approx(delay, 0.001) == 9.950

    # مع احتساب الوقت المنقضي fetch_time
    now = time.time()
    past_fetch = now - 2.0  # مضت ثانيتان منذ جلب البيانات
    # remaining = 8.0s -> delay = 8.0 - 0.100 + 0.050 = 7.950s
    delay_with_fetch = timer.calculate_fire_delay(open_in_seconds=10.0, fetch_time=past_fetch)
    assert pytest.approx(delay_with_fetch, 0.050) == 7.950

    # عندما يكون الوقت المتبقي أقل من الصفر
    assert timer.calculate_fire_delay(open_in_seconds=0.0) == 0.0


@pytest.mark.anyio
async def test_wait_until_open_short_duration():
    """التحقق من دقة الانتظار في wait_until_open لفترة قصيرة."""
    timer = PrecisionTimer(offset_ms=0.0, default_rtt_s=0.0)

    # نطلب انتظار ما يعادل 0.05 ثانية
    start = time.time()
    waited = await timer.wait_until_open(open_in_seconds=0.05)
    elapsed = time.time() - start

    assert waited > 0.0
    # الدقة ضمن هامش ±20ms
    assert pytest.approx(elapsed, abs=0.020) == 0.05


@pytest.mark.anyio
async def test_wait_until_open_zero_delay():
    """التحقق من الإرجاع الفوري عند انعدام التأخير."""
    timer = PrecisionTimer()
    waited = await timer.wait_until_open(open_in_seconds=0.0)
    assert waited == 0.0


def test_get_timing_report():
    """التحقق من بنية التقرير الزمني."""
    timer = PrecisionTimer(offset_ms=45.0)
    timer.record_rtt(0.120)

    report = timer.get_timing_report()
    assert report["offset_ms"] == 45.0
    assert report["avg_rtt_ms"] == 120.0
    assert "clock_delta_ms" in report
    assert "clock_state" in report
    assert report["rtt_samples_count"] == 1
