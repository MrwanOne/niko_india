"""
tests/test_p3_0_setup.py
اختبارات مهمة P3-0:
- استيراد حزم src.domain و src.services
- قراءة إعدادات Phase 3 من settings.yaml
- التأكد من وجود دوال query_rain_result و query_packet_record في AsyncNikoClient
"""

from __future__ import annotations

import inspect
import pytest
from unittest.mock import AsyncMock, patch

from config.settings import get
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse


def test_packages_importable():
    """التحقق من إمكانية استيراد حزم النطاق والخدمات الجديدة."""
    import src.domain
    import src.services

    assert src.domain is not None
    assert src.services is not None


def test_phase3_settings_loaded():
    """التحقق من تحميل إعدادات Phase 3 بنجاح من settings.yaml."""
    # scanner
    assert get("scanner.enabled") is True
    assert get("scanner.interval_fast") == 3.0
    assert get("scanner.popular_pages") == 12
    assert get("scanner.explore_pages") == 2
    assert get("scanner.inspect_concurrency") == 20

    # sniper
    assert get("sniper.enabled") is True
    assert get("sniper.max_concurrent_rooms") == 2
    assert get("sniper.tcp_warmup_before_s") == 3.0
    assert get("sniper.squad_size_full") == 14
    assert get("sniper.double_recv_enabled") is True
    assert get("sniper.double_recv_attempts") == 8

    # timing
    assert get("timing.offset_ms") == 50.0

    # token_recovery
    assert get("token_recovery.enabled") is True
    assert get("token_recovery.check_interval_min") == 30
    assert get("token_recovery.isolate_on_failure") is True


def test_async_client_has_missing_methods():
    """التحقق من وجود دوال query_rain_result و query_packet_record في AsyncNikoClient."""
    assert hasattr(AsyncNikoClient, "query_rain_result")
    assert hasattr(AsyncNikoClient, "query_packet_record")

    # فحص توقيع الدوال
    sig_rain = inspect.signature(AsyncNikoClient.query_rain_result)
    assert "room_id" in sig_rain.parameters
    assert "red_packet_id" in sig_rain.parameters

    sig_record = inspect.signature(AsyncNikoClient.query_packet_record)
    assert "page_no" in sig_record.parameters
    assert "page_size" in sig_record.parameters


@pytest.mark.anyio
async def test_query_rain_result_call():
    """التحقق من قيام query_rain_result باستدعاء call بالمعاملات الصحيحة."""
    client = AsyncNikoClient(name="test_bot", cfg={})
    fake_resp = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 250}})

    with patch.object(client, "call", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = fake_resp
        res = await client.query_rain_result(room_id="101010", red_packet_id="pkt_999")

        assert res.ok()
        assert res.data["amount"] == 250
        mock_call.assert_awaited_once_with(
            "vivalive-activity",
            "v.acti.queryUserRedPacketRainReceiveResult",
            "queryUserRedPacketRainReceiveResult",
            {"roomId": "101010", "redPacketId": "pkt_999"},
        )


@pytest.mark.anyio
async def test_query_packet_record_call():
    """التحقق من قيام query_packet_record باستدعاء call بالمعاملات الصحيحة."""
    client = AsyncNikoClient(name="test_bot", cfg={})
    fake_resp = AsyncNikoResponse({"code": 200, "success": True, "items": [{"id": "rec_1"}]})

    with patch.object(client, "call", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = fake_resp
        res = await client.query_packet_record(page_no=2, page_size=15)

        assert res.ok()
        assert len(res.items) == 1
        mock_call.assert_awaited_once_with(
            "vivalive-activity",
            "v.acti.queryUserReceiveRecord",
            "queryUserReceiveRecord",
            {"pageNo": 2, "pageSize": 15},
        )
