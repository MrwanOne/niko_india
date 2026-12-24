"""
tests/test_scanner_service.py
اختبارات وحدة خدمة المسح المستمر ScannerService (Phase 3 — P3-4).
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from src.domain.room import Packet, RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.services.scanner_service import ScannerService


@pytest.fixture
def mock_scout_client():
    """عميل مستطلع وهمي لاختبار المسح."""
    client = AsyncNikoClient(name="scout_bot", cfg={})
    return client


# ─── 1. اختبار مسح اللوبي والفلترة ──────────────────────────────────────────

@pytest.mark.anyio
async def test_fetch_lobby_rooms_filtering_and_dedup(mock_scout_client):
    """التحقق من جلب وتصفية الغرف المؤهلة وإزالة المكررات."""
    queue = asyncio.PriorityQueue()
    scanner = ScannerService(client=mock_scout_client, queue=queue)
    scanner.popular_pages = 2
    scanner.explore_pages = 1

    # استجابة وهمية لصفحات اللوبي
    page1 = AsyncNikoResponse({
        "code": 200, "success": True,
        "items": [
            {"roomId": "r1", "hasRedPacket": True, "title": "غرفة مؤهلة 1"},
            {"roomId": "r2", "hasRedPacket": False, "title": "بدون حقيبة"},
            {"roomId": "r3", "hasRedPacket": True, "needPassword": True, "title": "محمية برمز"},
        ]
    })
    page2 = AsyncNikoResponse({
        "code": 200, "success": True,
        "items": [
            {"roomId": "r1", "hasRedPacket": True, "title": "مكررة"},
            {"roomId": "r4", "hasRedPacket": True, "title": "مؤهلة 4"},
        ]
    })
    page_exp = AsyncNikoResponse({
        "code": 200, "success": True,
        "items": [
            {"roomId": "r5", "hasRedPacket": True, "title": "استكشاف مؤهلة 5"},
            {"roomId": "r4", "hasRedPacket": True, "title": "مكررة من الاستكشاف"},
        ]
    })

    async def fake_get_popular(page, page_size):
        return page1 if page == 1 else page2

    async def fake_get_explore(page, page_size):
        return page_exp

    with patch.object(mock_scout_client, "get_popular_rooms", side_effect=fake_get_popular), \
         patch.object(mock_scout_client, "get_explore_rooms", side_effect=fake_get_explore):

        unique_rooms = await scanner._fetch_lobby_rooms()

        room_ids = [r["roomId"] for r in unique_rooms]
        # يجب قبول: r1 و r4 و r5 فقط
        # استبعاد: r2 (بدون حقيبة), r3 (محمية بكلمة سر), والمكررات
        assert sorted(room_ids) == ["r1", "r4", "r5"]


# ─── 2. اختبار فحص تفاصيل الحقائب عبر Semaphore ──────────────────────────────

@pytest.mark.anyio
async def test_inspect_candidate_rooms(mock_scout_client):
    """التحقق من استعلام الحقائب بالتوازي وبناء المرشحين."""
    queue = asyncio.PriorityQueue()
    scanner = ScannerService(client=mock_scout_client, queue=queue)

    rooms = [
        {"roomId": "r1", "title": "غرفة 1"},
        {"roomId": "r2", "title": "غرفة 2 (فارغة)"},
    ]

    r1_data = AsyncNikoResponse({
        "code": 200, "success": True,
        "data": {
            "redPacket": {
                "redPacketId": "pkt_1",
                "redPacketWaitTime": 20,
                "redPacketAmount": 1000,
                "conditionType": 0,
            }
        }
    })
    r2_data = AsyncNikoResponse({"code": 200, "success": True, "data": {}})

    async def fake_query_packets(room_id):
        return r1_data if room_id == "r1" else r2_data

    with patch.object(mock_scout_client, "query_ongoing_packets", side_effect=fake_query_packets):
        candidates = await scanner._inspect_candidate_rooms(rooms)

        assert len(candidates) == 1
        assert candidates[0].room_id == "r1"
        assert candidates[0].top_packet.packet_id == "pkt_1"


# ─── 3. اختبار حساب فترة المسح التكيفية ───────────────────────────────────────

def test_calculate_adaptive_interval(mock_scout_client):
    """التحقق من ملاءمة سرعة المسح بناءً على أقرب حقيبة."""
    queue = asyncio.PriorityQueue()
    scanner = ScannerService(client=mock_scout_client, queue=queue)

    # حالة أ: لا مرشحين -> وضع الخمول (idle)
    assert scanner._calculate_adaptive_interval([]) == scanner.interval_idle

    # حالة ب: مرشح قريب جداً (< 30s) -> سريع (fast)
    p_fast = Packet(packet_id="p1", open_in=15.0, amount=500, condition=0, source="active")
    c_fast = RoomCandidate(priority=15.0, room_id="r_fast", packets=[p_fast])
    assert scanner._calculate_adaptive_interval([c_fast]) == scanner.interval_fast

    # حالة ج: مطر كوينز -> سريع (fast)
    p_rain = Packet(packet_id="pr", open_in=0.0, amount=2000, condition=-1, source="rain")
    c_rain = RoomCandidate(priority=-1000.0, room_id="r_rain", packets=[p_rain])
    assert scanner._calculate_adaptive_interval([c_rain]) == scanner.interval_fast

    # حالة د: مرشح متوسط المدى (45s) -> عادي (normal)
    p_norm = Packet(packet_id="p2", open_in=45.0, amount=500, condition=0, source="active")
    c_norm = RoomCandidate(priority=45.0, room_id="r_norm", packets=[p_norm])
    assert scanner._calculate_adaptive_interval([c_norm]) == scanner.interval_normal

    # حالة هـ: مرشح بعيد جداً (200s) -> خمول (idle)
    p_slow = Packet(packet_id="p3", open_in=200.0, amount=500, condition=0, source="active")
    c_slow = RoomCandidate(priority=200.0, room_id="r_slow", packets=[p_slow])
    assert scanner._calculate_adaptive_interval([c_slow]) == scanner.interval_idle


# ─── 4. اختبار دورة مسح واحدة (scan_once) وتغذية الطابور ─────────────────────

@pytest.mark.anyio
async def test_scan_once_enqueues_and_callbacks(mock_scout_client):
    """التحقق من إيداع المرشحين في الطابور واستدعاء الـ callback."""
    queue = asyncio.PriorityQueue()
    discovered_callback_items = []

    def on_found(candidate):
        discovered_callback_items.append(candidate.room_id)

    scanner = ScannerService(
        client=mock_scout_client,
        queue=queue,
        on_candidate_found=on_found,
    )

    fake_rooms = [{"roomId": "r100", "hasRedPacket": True}]
    p_cand = Packet(packet_id="pkt_100", open_in=5.0, amount=500, condition=0, source="active")
    fake_candidate = RoomCandidate(priority=5.0, room_id="r100", packets=[p_cand])

    with patch.object(scanner, "_fetch_lobby_rooms", new_callable=AsyncMock, return_value=fake_rooms), \
         patch.object(scanner, "_inspect_candidate_rooms", new_callable=AsyncMock, return_value=[fake_candidate]):

        candidates = await scanner.scan_once()

        assert len(candidates) == 1
        assert queue.qsize() == 1
        item = await queue.get()
        assert item.room_id == "r100"

        # التحقق من تشغيل callback
        assert discovered_callback_items == ["r100"]
        assert scanner.cycles_count == 1
        assert scanner.total_candidates_found == 1


# ─── 5. اختبار بدء وإيقاف الخدمة في الخلفية ─────────────────────────────────

@pytest.mark.anyio
async def test_scanner_service_lifecycle(mock_scout_client):
    """التحقق من بدء وإيقاف مهمة المسح في الخلفية بسلاسة."""
    queue = asyncio.PriorityQueue()
    scanner = ScannerService(client=mock_scout_client, queue=queue)

    with patch.object(scanner, "scan_once", new_callable=AsyncMock, return_value=[]):
        await scanner.start()
        assert scanner._running is True
        assert scanner._task is not None

        # ترك الدورة تعمل لحظة
        await asyncio.sleep(0.02)

        await scanner.stop()
        assert scanner._running is False
        assert scanner._task is None


def test_scanner_status_report(mock_scout_client):
    """التحقق من صحة تقرير حالة الماسح."""
    queue = asyncio.PriorityQueue()
    scanner = ScannerService(client=mock_scout_client, queue=queue)
    scanner.cycles_count = 5
    scanner.total_rooms_found = 80
    scanner.total_candidates_found = 12

    report = scanner.status_report()
    assert report["running"] is False
    assert report["cycles_count"] == 5
    assert report["total_rooms_found"] == 80
    assert report["total_candidates_found"] == 12
    assert "last_scan_duration_ms" in report
