"""
tests/test_token_recovery.py
اختبارات وحدة الفحص الصحي واسترداد التوكنات التلقائي (Phase 3 — P3-6).
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from src.domain.account_pool import AccountPool
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse


@pytest.fixture
def test_pool():
    """تجهيز أسطول حسابات للاختبار."""
    pool = AccountPool()
    c1 = AsyncNikoClient(name="bot1", cfg={"credentials": {"user_id": "u1", "token": "tok1"}})
    c2 = AsyncNikoClient(name="bot2", cfg={"credentials": {"user_id": "u2", "token": "tok2"}})
    c3 = AsyncNikoClient(name="bot3", cfg={"credentials": {"user_id": "u3", "token": "tok3"}})
    pool._clients["bot1"] = c1
    pool._clients["bot2"] = c2
    pool._clients["bot3"] = c3
    return pool


# ─── 1. اختبار فحص صحة الحساب (check_bot_health) ─────────────────────────────

@pytest.mark.anyio
async def test_check_bot_health_healthy(test_pool):
    """التحقق من صحة الحساب عند نجاح get_balance."""
    client = test_pool.get_client("bot1")
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 1250}})

    with patch.object(client, "get_balance", new_callable=AsyncMock, return_value=resp_ok):
        res = await test_pool.check_bot_health("bot1")

        assert res["status"] == "healthy"
        assert res["coins"] == 1250
        assert test_pool.is_isolated("bot1") is False


@pytest.mark.anyio
async def test_check_bot_health_token_expired(test_pool):
    """التحقق من كشف انتهاء صلاحية التوكن وعزل الحساب تلقائياً."""
    client = test_pool.get_client("bot2")
    resp_expired = AsyncNikoResponse({
        "code": 401,
        "success": False,
        "message": "user token expired or invalid",
    })

    with patch.object(client, "get_balance", new_callable=AsyncMock, return_value=resp_expired):
        res = await test_pool.check_bot_health("bot2")

        assert res["status"] == "token_expired"
        assert test_pool.is_isolated("bot2") is True
        assert test_pool._isolated["bot2"] == "token_expired"
        assert test_pool.active_count == 2


@pytest.mark.anyio
async def test_check_bot_health_reactivates_recovering_bot(test_pool):
    """التحقق من إعادة تنشيط البوت تلقائياً إذا اجتاز الفحص بعد عزله المؤقت."""
    test_pool.isolate("bot1", "token_expired")
    assert test_pool.is_isolated("bot1") is True

    client = test_pool.get_client("bot1")
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 500}})

    with patch.object(client, "get_balance", new_callable=AsyncMock, return_value=resp_ok):
        res = await test_pool.check_bot_health("bot1")

        assert res["status"] == "healthy"
        assert test_pool.is_isolated("bot1") is False


# ─── 2. اختبار الفحص الجماعي (health_check_all) ──────────────────────────────

@pytest.mark.anyio
async def test_health_check_all(test_pool):
    """التحقق من فحص صحة جميع حسابات الأسطول بالتوازي."""
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 100}})
    resp_fail = AsyncNikoResponse({"code": 401, "success": False, "message": "token error"})

    with patch.object(test_pool._clients["bot1"], "get_balance", new_callable=AsyncMock, return_value=resp_ok), \
         patch.object(test_pool._clients["bot2"], "get_balance", new_callable=AsyncMock, return_value=resp_fail), \
         patch.object(test_pool._clients["bot3"], "get_balance", new_callable=AsyncMock, return_value=resp_ok):

        report = await test_pool.health_check_all()

        assert len(report) == 3
        assert report["bot1"]["status"] == "healthy"
        assert report["bot2"]["status"] == "token_expired"
        assert report["bot3"]["status"] == "healthy"
        assert test_pool.active_count == 2
        assert test_pool.is_isolated("bot2") is True


# ─── 3. اختبار استرداد التوكن من SQLite (attempt_token_recovery) ─────────────

@pytest.mark.anyio
async def test_attempt_token_recovery_success(test_pool):
    """التحقق من استرداد الجلسة بنجاح من SQLite وإعادة تنشيط البوت."""
    test_pool.isolate("bot2", "token_expired")
    saved_session = {
        "token": "new_refreshed_token",
        "user_id": "u2",
        "uid": 1234,
        "device_id": "dev_2",
    }
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 800}})

    with patch("src.domain.account_pool.session_store.load", return_value=saved_session), \
         patch.object(test_pool._clients["bot2"], "get_balance", new_callable=AsyncMock, return_value=resp_ok):

        success = await test_pool.attempt_token_recovery("bot2")

        assert success is True
        assert test_pool.is_isolated("bot2") is False
        assert test_pool.active_count == 3
        # تم تطبيق التوكن الجديد
        assert test_pool._clients["bot2"].token == "new_refreshed_token"


@pytest.mark.anyio
async def test_attempt_token_recovery_no_session(test_pool):
    """التحقق من فشل الاسترداد عند عدم وجود جلسة محفوظة في SQLite."""
    test_pool.isolate("bot2", "token_expired")

    with patch("src.domain.account_pool.session_store.load", return_value=None):
        success = await test_pool.attempt_token_recovery("bot2")
        assert success is False
        assert test_pool.is_isolated("bot2") is True


# ─── 4. اختبار دورة حياة مراقب الصحة (Health Monitor) ────────────────────────

@pytest.mark.anyio
async def test_health_monitor_lifecycle(test_pool):
    """التحقق من بدء وإيقاف مراقب الصحة في الخلفية."""
    with patch.object(test_pool, "health_check_all", new_callable=AsyncMock, return_value={}):
        await test_pool.start_health_monitor(interval_min=1)
        assert test_pool._health_monitor_running is True
        assert getattr(test_pool, "_health_task", None) is not None

        # ترك الدورة تعمل لحظة
        await asyncio.sleep(0.02)

        await test_pool.stop_health_monitor()
        assert test_pool._health_monitor_running is False
        assert getattr(test_pool, "_health_task", None) is None
