"""
tests/test_coordinator_v4.py
اختبارات وحدة المنسق المركزي الموجه بالأحداث CoordinatorV4 (Phase 3 — P3-7).
"""

from __future__ import annotations

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.domain.account_pool import AccountPool
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.services.coordinator_v4 import CoordinatorV4


@pytest.fixture
def mock_pool_with_bots():
    """تجهيز أسطول حسابات جاهز للاختبار."""
    pool = AccountPool()
    c1 = AsyncNikoClient(name="bot1", cfg={"credentials": {"user_id": "u1", "token": "t1"}})
    c2 = AsyncNikoClient(name="bot2", cfg={"credentials": {"user_id": "u2", "token": "t2"}})
    pool._clients["bot1"] = c1
    pool._clients["bot2"] = c2
    return pool


# ─── 1. اختبار التهيئة والإعداد (setup) ───────────────────────────────────────

@pytest.mark.anyio
async def test_coordinator_setup_success(mock_pool_with_bots, tmp_path):
    """التحقق من نجاح إعداد المنسق، تهيئة الماسح والسنايبر، وجلب الأرصدة."""
    coordinator = CoordinatorV4(pool=mock_pool_with_bots)
    coordinator.closed_rooms_file = str(tmp_path / "closed.json")

    resp_bal = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 1500}})

    with patch.object(mock_pool_with_bots, "load", new_callable=AsyncMock), \
         patch.object(mock_pool_with_bots, "open_all", new_callable=AsyncMock), \
         patch.object(mock_pool_with_bots, "start_health_monitor", new_callable=AsyncMock) as m_health, \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_bal):

        ok = await coordinator.setup()

        assert ok is True
        assert coordinator.scanner is not None
        assert coordinator.sniper is not None
        assert coordinator.start_balances == {"bot1": 1500, "bot2": 1500}
        m_health.assert_awaited_once()


@pytest.mark.anyio
async def test_coordinator_setup_no_accounts():
    """التحقق من إرجاع False عند عدم وجود أي حسابات مفعّلة."""
    empty_pool = AccountPool()
    coordinator = CoordinatorV4(pool=empty_pool)

    with patch.object(empty_pool, "load", new_callable=AsyncMock):
        ok = await coordinator.setup()
        assert ok is False


@pytest.mark.anyio
async def test_coordinator_run_reports_setup_failure():
    """فشل التهيئة يجب أن يصل إلى CLI كحالة False غير ناجحة."""
    empty_pool = AccountPool()
    coordinator = CoordinatorV4(pool=empty_pool)
    readiness_states = []

    with patch.object(empty_pool, "load", new_callable=AsyncMock):
        started = await coordinator.run(on_ready=readiness_states.append)

    assert started is False
    assert readiness_states == [False]


# ─── 2. اختبار جلب أرصدة الأسطول (fetch_fleet_balances) ───────────────────────

@pytest.mark.anyio
async def test_fetch_fleet_balances(mock_pool_with_bots):
    """التحقق من جلب أرصدة الحسابات بالتوازي."""
    coordinator = CoordinatorV4(pool=mock_pool_with_bots)

    r1 = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 3000}})
    r2 = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 5000}})

    with patch.object(mock_pool_with_bots._clients["bot1"], "get_balance", new_callable=AsyncMock, return_value=r1), \
         patch.object(mock_pool_with_bots._clients["bot2"], "get_balance", new_callable=AsyncMock, return_value=r2):

        balances = await coordinator.fetch_fleet_balances()

        assert balances == {"bot1": 3000, "bot2": 5000}


# ─── 3. اختبار دورة حياة المنسق (start / stop) ───────────────────────────────

@pytest.mark.anyio
async def test_coordinator_start_and_stop(mock_pool_with_bots, tmp_path):
    """التحقق من تشغيل وإيقاف الماسح والسنايبر ومراقب الصحة بنظافة."""
    coordinator = CoordinatorV4(pool=mock_pool_with_bots)
    coordinator.closed_rooms_file = str(tmp_path / "closed.json")

    resp_bal = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 1000}})

    with patch.object(mock_pool_with_bots, "load", new_callable=AsyncMock), \
         patch.object(mock_pool_with_bots, "open_all", new_callable=AsyncMock), \
         patch.object(mock_pool_with_bots, "close_all", new_callable=AsyncMock) as m_close, \
         patch.object(mock_pool_with_bots, "start_health_monitor", new_callable=AsyncMock), \
         patch.object(mock_pool_with_bots, "stop_health_monitor", new_callable=AsyncMock) as m_stop_health, \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_bal):

        await coordinator.setup()

        # استبدال دوال start و stop في الماسح والسنايبر
        coordinator.scanner.start = AsyncMock()
        coordinator.scanner.stop = AsyncMock()
        coordinator.sniper.start = AsyncMock()
        coordinator.sniper.stop = AsyncMock()

        await coordinator.start()
        assert coordinator.running is True
        coordinator.scanner.start.assert_awaited_once()
        coordinator.sniper.start.assert_awaited_once()

        await coordinator.stop()
        assert coordinator.running is False
        coordinator.scanner.stop.assert_awaited_once()
        coordinator.sniper.stop.assert_awaited_once()
        m_stop_health.assert_awaited_once()
        m_close.assert_awaited_once()


# ─── 4. اختبار تنسيق التقرير النهائي (format_banner) ─────────────────────────

def test_format_banner(mock_pool_with_bots):
    """التحقق من إنشاء جدول الأرباح النهائي بصيغة واضحة ودقيقة."""
    coordinator = CoordinatorV4(pool=mock_pool_with_bots)
    coordinator.start_time = 1000.0

    coordinator.start_balances = {"bot1": 1000, "bot2": 2000}
    end_balances = {"bot1": 1500, "bot2": 3200}

    banner = coordinator.format_banner(end_balances)

    assert "إحصائيات منسق Niko v4 الشاملة" in banner
    assert "bot1" in banner
    assert "bot2" in banner
    assert "+500" in banner  # ربح bot1
    assert "+1,200" in banner  # ربح bot2
    assert "+1,700" in banner  # إجمالي الربح
