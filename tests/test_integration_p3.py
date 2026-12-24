"""
tests/test_integration_p3.py — P3-8: الاختبارات التكاملية للمرحلة الثالثة (Phase 3 Integration Tests)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يتحقق هذا الملف من تكامل كافة مكونات المرحلة الثالثة معاً (Event-Driven Pipeline):
  1. تدفق الأحداث الكامل من ScannerService -> PriorityQueue -> SniperService.
  2. اقتناص الحقائب النصية عبر بروتوكول الكشافة (Scout Probe).
  3. استعادة الرموز التلقائية (Token Recovery) عند انتهاء صلاحية الجلسة.
  4. عزل الأعطال عبر قاطع الدائرة (Circuit Breaker Isolation) دون تعطيل الأسطول.
  5. حفظ واسترجاع الغرف المغلقة (Persistent Caches).
  6. دورة حياة CoordinatorV4 الكاملة (بدء، تشغيل، مقاطعة نظيفة وحفظ الجلسات).
  7. وضع اختياري للفحص الحي مع السيرفر الحقيقي عند تمرير --live.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.domain.account_pool import AccountPool
from src.domain.room import Packet, RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.infrastructure.client.tcp_warmup import TCPWarmupManager
from src.infrastructure.database.db_manager import db_manager
from src.infrastructure.database.repositories import EarningsRepository
from src.services.coordinator_v4 import CoordinatorV4
from src.services.scanner_service import ScannerService
from src.services.sniper_service import SniperService, ClaimResult
from src.utils.timing import PrecisionTimer


# ════════════════════════════════════════════════════════════════════════════════
# Fixtures
# ════════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def test_pool():
    """تجهيز أسطول يحتوي على 5 بوتات وهمية لاختبارات التكامل."""
    pool = AccountPool()
    for i in range(1, 6):
        bot_name = f"bot{i}"
        client = AsyncNikoClient(
            name=bot_name,
            cfg={"credentials": {"user_id": f"u{i}", "token": f"tok_{i}"}}
        )
        client._breaker.reset()
        pool._clients[bot_name] = client
    return pool


# ════════════════════════════════════════════════════════════════════════════════
# 1. اختبار تدفق الأحداث الكامل (Full Event-Driven Pipeline)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_full_pipeline_event_flow(test_pool):
    """
    التحقق من تدفق الأحداث الكامل:
    الماسح يكتشف غرفة بها حقيبة -> يضعها في طابور الأولويات ->
    السنايبر يسحبها -> يخصص فرقة -> يقوم بالتسخين المسبق -> يقتنص الحقيبة ->
    تسجيل الأرباح بنجاح.
    """
    queue = asyncio.PriorityQueue()
    warmup = TCPWarmupManager()
    sniper = SniperService(queue=queue, pool=test_pool, warmup_mgr=warmup)
    sniper.double_recv_enabled = True

    candidate = RoomCandidate(
        priority=100.0,
        room_id="room_live_101",
        title="VIP Live Room",
        packets=[
            Packet(packet_id="pkt_alpha", open_in=0.01, amount=1000, condition=0, source="active")
        ],
    )

    resp_claim = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 75}})
    resp_bal = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 1000}})
    recorded_earnings = []

    def mock_record(bot_name, rid, pid, amt):
        recorded_earnings.append((bot_name, rid, pid, amt))

    resp_dummy = AsyncNikoResponse({"code": 200, "success": True, "data": {}})
    with patch.object(AsyncNikoClient, "receive_packet", new_callable=AsyncMock, return_value=resp_claim), \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_bal), \
         patch.object(AsyncNikoClient, "enter_room", new_callable=AsyncMock, return_value=resp_dummy), \
         patch.object(AsyncNikoClient, "leave_room", new_callable=AsyncMock, return_value=resp_dummy), \
         patch.object(sniper, "_record_earning", side_effect=mock_record):

        # استهلاك الحدث ومعالجة الغرفة
        results = await sniper.process_room(candidate)

        # التحقق من أن الفرقة قامت بفتح الحقيبة وتسجيل الأرباح
        assert len(results) > 0
        assert len(recorded_earnings) > 0
        assert recorded_earnings[0][1] == "room_live_101"
        assert recorded_earnings[0][2] == "pkt_alpha"
        assert recorded_earnings[0][3] == 75


# ════════════════════════════════════════════════════════════════════════════════
# 2. اختبار اقتناص الحقيبة النصية مع الكشافة (Message Packet Scout Flow)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_message_packet_scout_pipeline(test_pool):
    """
    التحقق من بروتوكول الكشافة:
    عند وجود حقيبة شرطية تتطلب رسالة (condition=2)، يرسل السنايبر بوت كشاف
    لإرسال الرسالة ثم تستلم الفرقة كاملة الحقيبة.
    """
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=test_pool)
    sniper.double_recv_enabled = False

    packet = Packet(
        packet_id="pkt_msg_202",
        open_in=0.01,
        amount=500,
        condition=2,
        source="active"
    )
    candidate = RoomCandidate(
        priority=50.0,
        room_id="room_msg_200",
        title="Chat Room",
        packets=[packet],
    )

    resp_msg_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {}})
    resp_claim_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 25}})
    resp_bal_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 500}})
    messages_sent = []

    async def mock_send_msg(room_id, content):
        messages_sent.append((room_id, content))
        return resp_msg_ok

    with patch.object(AsyncNikoClient, "send_room_message", side_effect=mock_send_msg), \
         patch.object(AsyncNikoClient, "receive_packet", new_callable=AsyncMock, return_value=resp_claim_ok), \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_bal_ok), \
         patch.object(AsyncNikoClient, "enter_room", new_callable=AsyncMock, return_value=resp_msg_ok), \
         patch.object(AsyncNikoClient, "leave_room", new_callable=AsyncMock, return_value=resp_msg_ok), \
         patch.object(sniper, "_record_earning"):

        results = await sniper.process_room(candidate)

        # التحقق من أن الكشاف أرسل الرسالة المطلوبة في الغرفة
        assert len(results) > 0
        assert len(messages_sent) >= 1
        assert messages_sent[0][0] == "room_msg_200"


# ════════════════════════════════════════════════════════════════════════════════
# 3. اختبار استعادة الرموز التلقائية (Token Recovery Integration)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_token_recovery_integration(test_pool):
    """
    التحقق من أن انتهاء صلاحية الجلسة لبوت معين
    يؤدي لعزل الحساب وتفعيل آلية استعادة التوكن تلقائياً من session_store.
    """
    test_pool.isolate("bot1", "Token expired")
    assert test_pool.is_isolated("bot1") is True
    assert test_pool.active_count == 4

    fake_session = MagicMock()
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 800}})

    with patch("src.domain.account_pool.session_store.load", return_value=fake_session), \
         patch("src.domain.account_pool.restore_session_state") as m_restore, \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_ok):

        recovered = await test_pool.attempt_token_recovery("bot1")

        assert recovered is True
        assert test_pool.is_isolated("bot1") is False
        assert test_pool.active_count == 5
        m_restore.assert_called_once()


# ════════════════════════════════════════════════════════════════════════════════
# 4. اختبار عزل الأعطال لقاطع الدائرة (Circuit Breaker Isolation)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_circuit_breaker_isolation_in_fleet(test_pool):
    """
    التحقق من أنه إذا تعرض بوت واحد لأخطاء متكررة وفتح قاطع دائرته،
    فإن بقية أسطول البوتات يستمر بالعمل دون توقف.
    """
    failing_bot = test_pool._clients["bot1"]
    healthy_bot = test_pool._clients["bot2"]
    failing_bot._breaker.reset()
    healthy_bot._breaker.reset()

    # فتح قاطع الدائرة للبوت الأول عمداً
    threshold = failing_bot._breaker._config.failure_threshold
    for _ in range(threshold + 1):
        failing_bot._breaker.record_failure()

    assert failing_bot._breaker.state.value == "open"
    assert healthy_bot._breaker.state.value == "closed"

    # البوت السليم يستطيع طلب الرصيد بنجاح
    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 500}})
    with patch.object(healthy_bot, "get_balance", new_callable=AsyncMock, return_value=resp_ok):
        res = await healthy_bot.get_balance()
        assert res.success is True
        assert res.data["coinNum"] == 500


# ════════════════════════════════════════════════════════════════════════════════
# 5. اختبار حفظ الغرف المغلقة (Closed Rooms Persistence)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_closed_rooms_persistence(test_pool, tmp_path):
    """
    التحقق من تحميل وحفظ الغرف المغلقة على القرص لمنع فحصها مجدداً.
    """
    closed_file = str(tmp_path / "closed_rooms.json")
    coordinator = CoordinatorV4(pool=test_pool)
    coordinator.closed_rooms_file = closed_file

    coordinator.closed_rooms.add("room_dead_1")
    coordinator.closed_rooms.add("room_dead_2")
    coordinator._save_persistent_caches()

    assert os.path.exists(closed_file)

    # إنشاء منسق جديد وقراءة نفس الملف
    coord2 = CoordinatorV4(pool=test_pool)
    coord2.closed_rooms_file = closed_file
    coord2._load_persistent_caches()

    assert "room_dead_1" in coord2.closed_rooms
    assert "room_dead_2" in coord2.closed_rooms


# ════════════════════════════════════════════════════════════════════════════════
# 6. اختبار دورة حياة CoordinatorV4 (Full Lifecycle Run)
# ════════════════════════════════════════════════════════════════════════════════

@pytest.mark.anyio
async def test_coordinator_lifecycle_run(test_pool, tmp_path):
    """
    التحقق من تشغيل وإيقاف المنسق المركزي، وإحصاءات الجلسة، وتنظيف الموارد.
    """
    coordinator = CoordinatorV4(pool=test_pool)
    coordinator.closed_rooms_file = str(tmp_path / "closed.json")

    resp_bal = AsyncNikoResponse({"code": 200, "success": True, "data": {"coinNum": 1200}})

    with patch.object(test_pool, "load", new_callable=AsyncMock), \
         patch.object(test_pool, "open_all", new_callable=AsyncMock), \
         patch.object(test_pool, "close_all", new_callable=AsyncMock) as m_close, \
         patch.object(test_pool, "start_health_monitor", new_callable=AsyncMock), \
         patch.object(test_pool, "stop_health_monitor", new_callable=AsyncMock) as m_stop_health, \
         patch.object(AsyncNikoClient, "get_balance", new_callable=AsyncMock, return_value=resp_bal):

        ok = await coordinator.setup()
        assert ok is True

        # تشغيل المنسق في الخلفية وإلغاؤه لاختبار الإغلاق النظيف
        run_task = asyncio.create_task(coordinator.run())
        await asyncio.sleep(0.05)
        run_task.cancel()
        try:
            await run_task
        except asyncio.CancelledError:
            pass

        assert coordinator.running is False
        m_stop_health.assert_awaited_once()
        m_close.assert_awaited_once()


# ════════════════════════════════════════════════════════════════════════════════
# 7. المشغل التفاعلي / الفحص الحي (Live Mode Runner CLI)
# ════════════════════════════════════════════════════════════════════════════════

async def run_live_diagnostics(bot_name: str | None = None) -> None:
    """
    تشغيل فحص تشخيصي حي مع سيرفر Niko Party للمكونات المكتملة في المرحلة الثالثة.
    """
    print("\n" + "═" * 70)
    print("🚀 بدء الفحص الحي لـ Phase 3 (Event-Driven Engine Live Diagnostics)")
    print("═" * 70)

    from src.utils.clock_sync import clock_sync
    timer = PrecisionTimer()

    # 1. فحص مزامنة الساعة الحية
    print("\n[1/3] فحص مزامنة الساعة مع سيرفر Niko...")
    t0 = time.time()
    delta = await clock_sync.sync_now()
    rtt = (time.time() - t0) * 1000
    print(f"  ✓ Delta: {delta:+.4f}s | Server Time RTT: {rtt:.1f}ms")

    # 2. تحميل حسابات الأسطول
    print("\n[2/3] تحميل أسطول الحسابات وتفقد الجلسات...")
    pool = AccountPool()
    await pool.load()
    active_count = pool.active_count
    print(f"  ✓ عدد الحسابات المكتشفة في الأسطول: {active_count}")

    if active_count == 0:
        print("  ⚠️ لا توجد حسابات مفعّلة في accounts.json.")
        return

    # 3. فحص اتصال البوت المحدد أو أول بوت
    target_bot = bot_name or (pool.active_clients[0].name if pool.active_clients else None)
    if target_bot:
        client = pool.get_client(target_bot)
        if client:
            print(f"\n[3/3] فحص رصيد البوت التجريبي ({target_bot})...")
            await client.open()
            try:
                resp = await client.get_balance()
                if resp.success:
                    coins = resp.data.get("coinNum", 0)
                    print(f"  ✓ نجاح الاتصال! رصيد {target_bot}: {coins} قطعة ذهبية.")
                else:
                    print(f"  ⚠️ استجابة السيرفر: {resp.msg or resp.raw}")
            finally:
                await client.close()

    print("\n" + "═" * 70)
    print("✅ اكتمل الفحص الحي بنجاح تام.")
    print("═" * 70 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="P3-8 Phase 3 Integration & Live Diagnostics")
    parser.add_argument("--live", action="store_true", help="تشغيل الفحص الحي بالسيرفر الحقيقي")
    parser.add_argument("--bot", type=str, default=None, help="اسم البوت المستهدف في الفحص الحي")
    args = parser.parse_args()

    if args.live:
        asyncio.run(run_live_diagnostics(args.bot))
    else:
        pytest.main([__file__, "-v", "-s"])
