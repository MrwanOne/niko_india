"""
tests/test_tcp_warmup.py
اختبارات وحدة مدير تدفئة اتصالات الشبكة TCP/TLS (Phase 3 — P3-3).
"""

from __future__ import annotations

import time
import pytest
from unittest.mock import AsyncMock, patch

from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.infrastructure.client.tcp_warmup import TCPWarmupManager
from src.utils.timing import PrecisionTimer


@pytest.fixture
def mock_client():
    """عميل بوت وهمي للاختبار."""
    cfg = {
        "credentials": {"user_id": "u_test", "uid": 1234, "token": "tok_test"},
        "profile": {"nickname": "Bot Test"},
        "device": {"device_id": "dev_test"},
    }
    client = AsyncNikoClient(name="test_bot", cfg=cfg)
    return client


@pytest.mark.anyio
async def test_warmup_client_success(mock_client):
    """التحقق من نجاح التدفئة وحفظ RTT وتحديث الحالة."""
    timer = PrecisionTimer(rtt_sample_size=5)
    manager = TCPWarmupManager(timer=timer, max_idle_warm_s=10.0)

    fake_resp = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 500}})

    async def fake_get_balance():
        import asyncio
        await asyncio.sleep(0.015)
        return fake_resp

    with patch.object(mock_client, "open", new_callable=AsyncMock) as m_open, \
         patch.object(mock_client, "get_balance", side_effect=fake_get_balance) as m_balance:

        mock_client._session = None
        result = await manager.warmup_client(mock_client)

        assert result is True
        m_open.assert_awaited_once()
        m_balance.assert_awaited_once()
        assert manager.is_warm("test_bot") is True
        # تم تسجيل عينة RTT في المؤقت
        assert len(timer._rtt_samples) == 1


@pytest.mark.anyio
async def test_warmup_client_already_warm_skips(mock_client):
    """التحقق من تخطي التدفئة إذا كان المقبس دافئاً بالفعل."""
    manager = TCPWarmupManager(max_idle_warm_s=15.0)
    manager._last_warmup["test_bot"] = time.time()  # تم تدفئته الآن

    with patch.object(mock_client, "get_balance", new_callable=AsyncMock) as m_balance:
        result = await manager.warmup_client(mock_client)
        assert result is True
        m_balance.assert_not_awaited()

        # إجبار التدفئة عبر force=True
        fake_resp = AsyncNikoResponse({"code": 200, "success": True})
        m_balance.return_value = fake_resp
        result_forced = await manager.warmup_client(mock_client, force=True)
        assert result_forced is True
        m_balance.assert_awaited_once()


@pytest.mark.anyio
async def test_warmup_client_failure(mock_client):
    """التحقق من التعامل الآمن مع فشل الاستجابة من الخادم."""
    manager = TCPWarmupManager()
    fail_resp = AsyncNikoResponse({"code": 500, "success": False, "message": "Server Error"})

    with patch.object(mock_client, "open", new_callable=AsyncMock), \
         patch.object(mock_client, "get_balance", new_callable=AsyncMock, return_value=fail_resp):

        result = await manager.warmup_client(mock_client)
        assert result is False
        assert manager.is_warm("test_bot") is False


@pytest.mark.anyio
async def test_warmup_squad_parallel():
    """التحقق من تدفئة كتيبة حسابات بالتوازي."""
    manager = TCPWarmupManager()

    c1 = AsyncNikoClient(name="bot1", cfg={})
    c2 = AsyncNikoClient(name="bot2", cfg={})
    c3 = AsyncNikoClient(name="bot3", cfg={})

    resp_ok = AsyncNikoResponse({"code": 200, "success": True})
    resp_fail = AsyncNikoResponse({"code": -1, "success": False})

    with patch.object(c1, "get_balance", new_callable=AsyncMock, return_value=resp_ok), \
         patch.object(c2, "get_balance", new_callable=AsyncMock, return_value=resp_ok), \
         patch.object(c3, "get_balance", new_callable=AsyncMock, return_value=resp_fail), \
         patch.object(c1, "open", new_callable=AsyncMock), \
         patch.object(c2, "open", new_callable=AsyncMock), \
         patch.object(c3, "open", new_callable=AsyncMock):

        results = await manager.warmup_squad([c1, c2, c3])

        assert results == {
            "bot1": True,
            "bot2": True,
            "bot3": False,
        }
        assert manager.is_warm("bot1") is True
        assert manager.is_warm("bot2") is True
        assert manager.is_warm("bot3") is False


def test_reset_and_status_report():
    """التحقق من إعادة التعيين واستخراج التقرير."""
    manager = TCPWarmupManager(max_idle_warm_s=25.0)
    manager._last_warmup["bot1"] = time.time()
    manager._last_warmup["bot2"] = time.time() - 30.0  # منتهي الصلاحية (> 25s)

    report = manager.status_report()
    assert report["active_warm_count"] == 1
    assert report["tracked_bots"]["bot1"]["is_warm"] is True
    assert report["tracked_bots"]["bot2"]["is_warm"] is False

    # إعادة تعيين bot1
    manager.reset("bot1")
    assert "bot1" not in manager._last_warmup
    assert "bot2" in manager._last_warmup

    # إعادة تعيين الجميع
    manager.reset()
    assert len(manager._last_warmup) == 0
