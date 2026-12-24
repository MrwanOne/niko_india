"""
tests/test_sniper_service.py
اختبارات وحدة محرك الاقتناص الذكي SniperService (Phase 3 — P3-5).
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.domain.account_pool import AccountPool
from src.domain.room import Packet, RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.services.sniper_service import SniperService, get_stagger_delay


@pytest.fixture
def mock_pool():
    """تجهيز أسطول حسابات وهمي للاختبار."""
    pool = AccountPool()
    for i in range(1, 10):
        c = AsyncNikoClient(name=f"bot{i}", cfg={})
        pool._clients[f"bot{i}"] = c
    return pool


# ─── 1. اختبار حساب التباعد البشري (Gaussian Stagger) ────────────────────────

def test_stagger_delay_calculation():
    """التحقق من أن التباعد البشري يقع ضمن الحدود الآمنة والمحددة."""
    d0 = get_stagger_delay(0, 10)
    d1 = get_stagger_delay(1, 10)
    d5 = get_stagger_delay(5, 10)

    assert 0.14 <= d0 <= 0.35
    assert d1 > d0
    assert d5 > d1


# ─── 2. اختبار اقتناص الحقيبة المباشرة (cond=0) ──────────────────────────────

@pytest.mark.anyio
async def test_claim_direct_packet(mock_pool):
    """التحقق من اقتناص حقيبة مباشرة وحفظ الأرباح."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)
    sniper.double_recv_enabled = False  # إيقاف المزدوج لتبسيط الفحص

    packet = Packet(packet_id="pkt_dir", open_in=0.0, amount=500, condition=0, source="active")
    squad = mock_pool.get_squad(size=3)

    resp_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 50}})

    with patch.object(AsyncNikoClient, "receive_packet", new_callable=AsyncMock, return_value=resp_ok), \
         patch.object(sniper, "_record_earning") as m_record:

        result = await sniper._claim_packet(squad, packet, room_id="r101")

        assert result.packet_id == "pkt_dir"
        assert result.total_coins == 150  # 3 bots * 50 coins
        assert len(result.claimed_by) == 3
        assert m_record.call_count == 3


# ─── 3. اختبار مطر الكوينز (Rain Strike) ─────────────────────────────────────

@pytest.mark.anyio
async def test_claim_rain_packet(mock_pool):
    """التحقق من اقتناص مطر الكوينز عبر submit_rain ثم query_rain_result."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    packet = Packet(packet_id="pkt_rain", open_in=0.0, amount=2000, condition=-1, source="rain")
    squad = mock_pool.get_squad(size=2)

    resp_submit = AsyncNikoResponse({"code": 200, "success": True})
    resp_result = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 300}})

    with patch.object(AsyncNikoClient, "submit_rain", new_callable=AsyncMock, return_value=resp_submit), \
         patch.object(AsyncNikoClient, "query_rain_result", new_callable=AsyncMock, return_value=resp_result), \
         patch.object(sniper, "_record_earning"), \
         patch.object(sniper, "_background_rain_resolve", new_callable=AsyncMock) as m_resolve, \
         patch("src.services.sniper_service.get_stagger_delay", return_value=0.0):

        result = await sniper._claim_packet(squad, packet, room_id="r_rain")

        assert result.is_rain is True
        assert sniper.total_rain_packets == 1
        m_resolve.assert_called_once()


# ─── 4. اختبار بروتوكول المستطلع الذكي (Scout Probe) ────────────────────────

@pytest.mark.anyio
async def test_scout_probe_detects_closed_chat(mock_pool):
    """التحقق من كشف الشات المقفل مبكراً وتخطي بقية البوتات فوراً."""
    queue = asyncio.PriorityQueue()
    closed_rooms = set()
    sniper = SniperService(queue=queue, pool=mock_pool, closed_rooms=closed_rooms)

    packet = Packet(packet_id="pkt_msg", open_in=0.0, amount=500, condition=2, source="active")
    squad = mock_pool.get_squad(size=5)

    # رسالة المستطلع تفشل بسبب غلق الشات
    resp_fail = AsyncNikoResponse({
        "code": 3015203,
        "success": False,
        "message": "room public msg close",
    })

    with patch.object(AsyncNikoClient, "send_room_message", new_callable=AsyncMock, return_value=resp_fail) as m_send, \
         patch.object(AsyncNikoClient, "receive_packet", new_callable=AsyncMock) as m_recv:

        result = await sniper._claim_packet(squad, packet, room_id="r_closed")

        # يجب استدعاء send_room_message مرة واحدة فقط (المستطلع)!
        assert m_send.await_count == 1
        # منع باقي البوتات من الإرسال والاستلام
        m_recv.assert_not_awaited()
        # إضافة الغرفة لقائمة الغرف المغلقة
        assert "r_closed" in closed_rooms
        assert result.total_coins == 0


@pytest.mark.anyio
async def test_scout_probe_success_allows_squad(mock_pool):
    """التحقق من إكمال الكتيبة للاقتناص بأمان عند نجاح المستطلع."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)
    sniper.double_recv_enabled = False

    packet = Packet(packet_id="pkt_msg_ok", open_in=0.0, amount=500, condition=2, source="active")
    squad = mock_pool.get_squad(size=3)

    resp_msg_ok = AsyncNikoResponse({"code": 200, "success": True})
    resp_recv_ok = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 75}})

    with patch.object(AsyncNikoClient, "send_room_message", new_callable=AsyncMock, return_value=resp_msg_ok), \
         patch.object(AsyncNikoClient, "receive_packet", new_callable=AsyncMock, return_value=resp_recv_ok), \
         patch.object(sniper, "_record_earning"):

        result = await sniper._claim_packet(squad, packet, room_id="r_open")

        assert result.total_coins == 225  # 3 bots * 75 coins
        assert len(result.claimed_by) == 3


# ─── 5. اختبار الاستلام المزدوج (Double Receive) ──────────────────────────────

@pytest.mark.anyio
async def test_double_receive():
    """التحقق من الاستلام المزدوج والتوقف عند انتهاء الحصص."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=AccountPool())
    sniper.double_recv_attempts = 4

    client = AsyncNikoClient(name="primary_bot", cfg={})

    # أول محاولتين تعيدان كوينز، الثالثة تعيد 0 (نفدت الحصص)
    resp1 = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 40}})
    resp2 = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 30}})
    resp3 = AsyncNikoResponse({"code": 200, "success": True, "data": {"amount": 0}})

    responses = [resp1, resp2, resp3]

    async def fake_receive(*args, **kwargs):
        return responses.pop(0) if responses else resp3

    with patch.object(client, "receive_packet", side_effect=fake_receive) as m_recv:
        doubled = await sniper._double_receive(client, packet_id="pkt_dbl", is_msg=False)

        assert doubled == 70  # 40 + 30
        assert m_recv.await_count == 3  # توقف عند 0 ولم يكمل للمحاولة 4


# ─── 6. اختبار دعم كتيبتين متزامنتين (Concurrent Rooms) ──────────────────────

@pytest.mark.anyio
async def test_concurrent_squads_execution(mock_pool):
    """التحقق من قدرة السنايبر على تشغيل غرفتين في آن واحد دون تداخل البوتات."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)
    sniper.max_concurrent_rooms = 2

    # تجهيز غرفتين مرشحتين
    p1 = Packet(packet_id="p_room1", open_in=0.0, amount=200, condition=0, source="active")
    p2 = Packet(packet_id="p_room2", open_in=0.0, amount=200, condition=0, source="active")
    c1 = RoomCandidate(priority=1.0, room_id="r1", packets=[p1])
    c2 = RoomCandidate(priority=2.0, room_id="r2", packets=[p2])

    engaged_squads = []

    async def fake_process_room(candidate):
        # تسجيل أسماء الحسابات المستخدمة في هذه الغرفة
        squad_names = list(sniper._engaged_bots)
        engaged_squads.append((candidate.room_id, set(squad_names)))
        await asyncio.sleep(0.05)
        return []

    with patch.object(sniper, "process_room", side_effect=fake_process_room):
        await queue.put(c1)
        await queue.put(c2)

        await sniper.start()
        # نترك السنايبر يعمل لمعالجة الغرفتين
        await asyncio.sleep(0.15)
        await sniper.stop()

        # تأكد من معالجة الغرفتين بالتوازي
        processed_rooms = [r[0] for r in engaged_squads]
        assert "r1" in processed_rooms
        assert "r2" in processed_rooms


# ─── 7. اختبار دورة حياة السنايبر وحالة التقرير ──────────────────────────────

@pytest.mark.anyio
async def test_sniper_lifecycle_and_report(mock_pool):
    """التحقق من بدء وإيقاف السنايبر واستخراج تقرير الأداء."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    await sniper.start()
    assert sniper._running is True
    assert sniper._consume_task is not None

    report_initial = sniper.status_report()
    assert report_initial["running"] is True
    assert report_initial["total_claimed_coins"] == 0

    await sniper.stop()
    assert sniper._running is False
    assert sniper._consume_task is None


# ─── 8. اختبار مسار اعتراض المطر الفوري الصاعق (Fast-Path Rain Strike) ────────

@pytest.mark.anyio
async def test_strike_rain_fast_bypasses_concurrency_limit(mock_pool):
    """التحقق من أن مسار المطر السريع ينطلق فوراً حتى وإن كانت الغرف المتزامنة ممتلئة بالكامل."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)
    sniper.max_concurrent_rooms = 1

    # محاكاة غرفة عادية تشغل الحد الأقصى للتزامن
    sniper._active_rooms["r_busy"] = asyncio.create_task(asyncio.sleep(10))

    # مرشح مطر وارد
    p_rain = Packet(packet_id="pkt_rain_fast", open_in=0.0, amount=2000, condition=-1, source="rain")
    c_rain = RoomCandidate(priority=-1000.0, room_id="r_rain_fast", packets=[p_rain])

    strike_executed = asyncio.Event()

    async def fake_process_rain(cand):
        strike_executed.set()
        return []

    with patch.object(sniper, "_process_rain_strike", side_effect=fake_process_rain):
        sniper.strike_rain_fast(c_rain)

        # يجب أن ينطلق فوراً دون الانتظار لانتهاء r_busy
        await asyncio.wait_for(strike_executed.wait(), timeout=0.5)
        assert strike_executed.is_set()
        assert "pkt_rain_fast" in sniper.claimed_ids

    await sniper.stop()


@pytest.mark.anyio
async def test_consume_loop_preempts_rain_from_queue(mock_pool):
    """التحقق من أن حلقة الاستهلاك تسحب المطر فوراً من الطابور دون تعطيل."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)
    sniper.max_concurrent_rooms = 1

    # حجز السنايبر بمهمة وهمية
    sniper._active_rooms["r_busy"] = asyncio.create_task(asyncio.sleep(5))

    p_rain = Packet(packet_id="pkt_rain_preempt", open_in=0.0, amount=2000, condition=-1, source="rain")
    c_rain = RoomCandidate(priority=-1000.0, room_id="r_rain_preempt", packets=[p_rain])

    rain_sniped = asyncio.Event()

    def fake_strike_rain(cand):
        rain_sniped.set()

    with patch.object(sniper, "strike_rain_fast", side_effect=fake_strike_rain):
        await queue.put(c_rain)
        await sniper.start()

        # يجب أن يسحب المطر من الطابور فوراً بالرغم من أن _active_rooms ممتلئة
        await asyncio.wait_for(rain_sniped.wait(), timeout=1.0)
        assert rain_sniped.is_set()
        await sniper.stop()


# ─── 11. اختبار منع تسريب البوتات حتى عند فشل مغادرة الغرفة ─────────────────

@pytest.mark.anyio
async def test_bot_leak_prevention_on_leave_room_failure(mock_pool):
    """التحقق من استحالة تسريب الحسابات حتى لو حدث انقطاع شبكة أو استثناء أثناء leave_room."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    packet = Packet(packet_id="pkt_leak_test", open_in=0.0, amount=500, condition=0, source="active")
    cand = RoomCandidate(priority=1.0, room_id="r_leak", packets=[packet])

    # محاكاة خطأ فادح في leave_room
    with patch.object(AsyncNikoClient, "leave_room", side_effect=ConnectionResetError("Socket reset")), \
         patch.object(AsyncNikoClient, "enter_room", new_callable=AsyncMock), \
         patch.object(sniper, "_claim_packet", new_callable=AsyncMock, return_value=MagicMock(total_coins=10)):

        results = await sniper.process_room(cand)

        # الحسابات يجب أن تكون تحررت تماماً بفضل الـ nested finally
        assert len(sniper._get_engaged_set()) == 0
        assert len(sniper._engaged_bots) == 0


# ─── 12. اختبار Watchdog التحرير التلقائي للحسابات (TTL) ─────────────────────

def test_engaged_bots_watchdog_ttl(mock_pool):
    """التحقق من أن الـ Watchdog يحرر أي حساب تم حجزه لأكثر من 25 ثانية تلقائياً."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    import time
    now = time.time()
    # إضافة بوت محجوز منذ 30 ثانية وبوت محجوز الآن
    sniper._engaged_bots["bot_stale"] = now - 30.0
    sniper._engaged_bots["bot_fresh"] = now - 5.0

    engaged = sniper._get_engaged_set()

    assert "bot_stale" not in engaged
    assert "bot_stale" not in sniper._engaged_bots
    assert "bot_fresh" in engaged
    assert "bot_fresh" in sniper._engaged_bots


# ─── 13. اختبار ضمان اقتناص المطر عبر استعارة الحسابات ───────────────────────

@pytest.mark.anyio
async def test_rain_priority_borrow_guarantee(mock_pool):
    """التحقق من أن المطر يستعير الحسابات النشطة حتى لو كانت جميعها محجوزة لغرف عادية."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    # حجز جميع البوتات في _engaged_bots
    import time
    for b in mock_pool.active_clients:
        sniper._engaged_bots[b.name] = time.time()

    p_rain = Packet(packet_id="pkt_rain_borrow", open_in=0.0, amount=2000, condition=-1, source="rain")
    c_rain = RoomCandidate(priority=-1000.0, room_id="r_rain_borrow", packets=[p_rain])

    with patch.object(sniper, "_enter_room", new_callable=AsyncMock), \
         patch.object(sniper, "_claim_packet", new_callable=AsyncMock, return_value=MagicMock(total_coins=500)), \
         patch.object(sniper, "_leave_room", new_callable=AsyncMock):

        results = await sniper._process_rain_strike(c_rain)

        # تم اقتناص المطر بنجاح عبر استعارة الحسابات بدلاً من تخطيه!
        assert len(results) == 1
        assert results[0].total_coins == 500


# ─── 14. اختبار قاطع الدورة للحقائب المنتهية (Circuit Breaker) ───────────────

@pytest.mark.anyio
async def test_dead_packet_circuit_breaker(mock_pool):
    """التحقق من وسم الحقيبة المنتهية (0.0s) كـ claimed لمنع تكرار محاولتها في الطابور إذا تعذر التخصيص."""
    queue = asyncio.PriorityQueue()
    sniper = SniperService(queue=queue, pool=mock_pool)

    p_dead = Packet(packet_id="pkt_dead_0s", open_in=0.0, amount=1000, condition=0, source="active")
    c_dead = RoomCandidate(priority=0.0, room_id="r_dead", packets=[p_dead])

    # تفريغ الأسطول مؤقتاً لمحاكاة عدم توفر حسابات
    with patch.object(mock_pool, "get_squad", return_value=[]):
        results = await sniper.process_room(c_dead)
        assert results == []
        # تم إضافتها فوراً لـ claimed_ids لأن open_in <= 0.0 لمنع الحلقة المفرغة
        assert "pkt_dead_0s" in sniper.claimed_ids


