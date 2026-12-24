"""
tests/test_domain.py
حزمة اختبارات شاملة لنماذج النطاق (Phase 3 — P3-1):
- Packet
- RoomCandidate
- AccountPool
"""

from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock, patch

from src.domain.room import Packet, RoomCandidate
from src.domain.account_pool import AccountPool
from src.infrastructure.client.base_client import AsyncNikoClient


# ─── 1. اختبارات فئة Packet ──────────────────────────────────────────────────

def test_packet_properties():
    """فحص الخصائص المشتقة من فئة Packet."""
    p_direct = Packet(packet_id="p1", open_in=10.0, amount=100, condition=0, source="active")
    assert p_direct.is_direct is True
    assert p_direct.is_follow is False
    assert p_direct.is_message is False
    assert p_direct.is_rain is False

    p_follow = Packet(packet_id="p2", open_in=5.0, amount=500, condition=1, source="active")
    assert p_follow.is_follow is True

    p_msg = Packet(packet_id="p3", open_in=12.0, amount=300, condition=2, source="active")
    assert p_msg.is_message is True

    p_rain = Packet(packet_id="p4", open_in=0.0, amount=2000, condition=-1, source="rain")
    assert p_rain.is_rain is True


def test_packet_cpm_calculation():
    """التحقق من حساب معدل الربح في الدقيقة (CPM)."""
    # 600 كوينز تنتظر 60 ثانية (دقيقة واحدة) -> CPM = 600
    p1 = Packet(packet_id="p1", open_in=60.0, amount=600, condition=0, source="active")
    assert pytest.approx(p1.cpm, 0.1) == 600.0

    # 1000 كوينز تنتظر 120 ثانية (دقيقتين) -> CPM = 500
    p2 = Packet(packet_id="p2", open_in=120.0, amount=1000, condition=0, source="active")
    assert pytest.approx(p2.cpm, 0.1) == 500.0


# ─── 2. اختبارات فئة RoomCandidate ───────────────────────────────────────────

def test_room_candidate_priority_calculation():
    """التحقق من معادلات الأولوية وترتيب الغرف."""
    p_rain = Packet(packet_id="pr", open_in=0.0, amount=2000, condition=-1, source="rain")
    p_huge = Packet(packet_id="ph", open_in=10.0, amount=6000, condition=0, source="active")
    p_large = Packet(packet_id="pl", open_in=10.0, amount=1200, condition=0, source="active")
    p_norm = Packet(packet_id="pn", open_in=10.0, amount=200, condition=0, source="active")

    # المطر أولوية مطلقة سالبة
    assert RoomCandidate.compute_priority(p_rain) < -900.0

    # الضخمة (0.40 * 10 = 4.0)
    assert RoomCandidate.compute_priority(p_huge) == pytest.approx(4.0)

    # الكبيرة (0.70 * 10 = 7.0)
    assert RoomCandidate.compute_priority(p_large) == pytest.approx(7.0)

    # العادية (10.0)
    assert RoomCandidate.compute_priority(p_norm) == pytest.approx(10.0)


def test_room_candidate_ordering():
    """التحقق من الترتيب التلقائي في طابور الأولويات."""
    c_rain = RoomCandidate(priority=-1000.0, room_id="r_rain")
    c_fast = RoomCandidate(priority=3.0, room_id="r_fast")
    c_slow = RoomCandidate(priority=25.0, room_id="r_slow")

    queue_list = [c_slow, c_rain, c_fast]
    queue_list.sort()

    assert queue_list == [c_rain, c_fast, c_slow]


def test_from_api_response_parsing():
    """اختبار تحليل استجابة API وبناء كائن RoomCandidate."""
    room_summary = {"roomId": "123456", "title": "غرفة الأساطير", "numbers": 85}
    ongoing_data = {
        "redPacket": {
            "redPacketId": "pkt_act",
            "redPacketWaitTime": 15,
            "redPacketAmount": 1500,
            "conditionType": 0,
        },
        "redPacketPool": [
            {
                "redPacketId": "pkt_pool",
                "redPacketWaitTime": 65,
                "redPacketAmount": 800,
                "conditionType": 1,
            }
        ],
        "redPacketRain": {
            "redPacketId": "pkt_rain",
            "redPacketAmount": 2000,
        },
    }

    claimed = set()
    closed = set()

    candidate = RoomCandidate.from_api_response(room_summary, ongoing_data, claimed, closed)
    assert candidate is not None
    assert candidate.room_id == "123456"
    assert candidate.title == "غرفة الأساطير"
    assert candidate.online == 85
    assert len(candidate.packets) == 3

    # التأكد من تصدر المطر أولاً دائماً
    assert candidate.top_packet.is_rain is True
    assert candidate.priority < -900.0


def test_from_api_response_filtering():
    """التحقق من فلترة الحقائب المستلمة والغرف المغلقة."""
    room_summary = {"roomId": "closed_room", "title": "شات مقفل"}
    ongoing_data = {
        "redPacket": {
            "redPacketId": "pkt_msg",
            "redPacketWaitTime": 5,
            "redPacketAmount": 500,
            "conditionType": 2,  # رسالة
        },
        "redPacketPool": [
            {
                "redPacketId": "pkt_claimed",
                "redPacketWaitTime": 30,
                "redPacketAmount": 200,
                "conditionType": 0,
            }
        ],
    }

    claimed = {"pkt_claimed"}
    closed = {"closed_room"}

    # الغرفة شاتها مغلق والحقيبة رسالة -> يجب تجاهلها
    # وحقيبة الـ pool مستلمة مسبقاً -> لا توجد حقائب متبقية
    candidate = RoomCandidate.from_api_response(room_summary, ongoing_data, claimed, closed)
    assert candidate is None


# ─── 3. اختبارات فئة AccountPool ─────────────────────────────────────────────

@pytest.fixture
def mock_accounts_file(tmp_path):
    """إنشاء ملف accounts.json وهمي للاختبارات."""
    data = {
        "accounts": {
            f"bot{i}": {
                "enabled": True,
                "credentials": {"user_id": f"u_{i}", "uid": 1000 + i, "token": f"tok_{i}"},
                "profile": {"nickname": f"Bot {i}"},
                "device": {"device_id": f"dev_{i}"},
            }
            for i in range(1, 15)
        }
    }
    # تعطيل حساب واحد للاختبار
    data["accounts"]["bot14"]["enabled"] = False

    p = tmp_path / "test_accounts.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


@pytest.mark.anyio
async def test_account_pool_loading(mock_accounts_file):
    """التحقق من تحميل الحسابات وتصفية المعطل منها."""
    pool = AccountPool()
    await pool.load(mock_accounts_file)

    # 14 حساب في الملف، لكن bot14 معطل -> يجب تحميل 13 حساباً
    assert pool.total_count == 13
    assert pool.active_count == 13
    assert pool.get_client("bot1") is not None
    assert pool.get_client("bot14") is None


@pytest.mark.anyio
async def test_account_pool_loading_specific_bots(mock_accounts_file):
    """التحقق من تحميل حسابات محددة بالاسم فقط."""
    pool = AccountPool()
    await pool.load(mock_accounts_file, "bot1", "bot3")

    assert pool.total_count == 2
    assert set(pool._clients.keys()) == {"bot1", "bot3"}


@pytest.mark.anyio
async def test_account_pool_squad_allocation(mock_accounts_file):
    """التحقق من تخصيص الكتائب والاستثناء والعزل."""
    pool = AccountPool()
    await pool.load(mock_accounts_file)

    # طلب كتيبة من 5 حسابات
    squad_5 = pool.get_squad(size=5, shuffle=False)
    assert len(squad_5) == 5

    # عزل حساب
    pool.isolate("bot1", reason="token_expired")
    assert pool.is_isolated("bot1") is True
    assert pool.active_count == 12

    # طلب كتيبة بعد عزل bot1 -> يجب ألا يحتوي عليه
    squad_check = pool.get_squad(size=13, shuffle=False)
    assert len(squad_check) == 12
    assert all(c.name != "bot1" for c in squad_check)

    # استثناء حسابات معينة (تعمل في غرفة أخرى)
    squad_excluded = pool.get_squad(size=5, exclude={"bot2", "bot3"})
    assert all(c.name not in {"bot2", "bot3"} for c in squad_excluded)

    # إعادة التنشيط
    assert pool.reactivate("bot1") is True
    assert pool.active_count == 13


@pytest.mark.anyio
async def test_determine_squad_size(mock_accounts_file):
    """التحقق من التحديد الذكي لحجم الكتيبة بحسب قيمة الحقيبة."""
    pool = AccountPool()
    await pool.load(mock_accounts_file)

    # مطر الكوينز -> القوة الكاملة
    size_rain = pool.determine_squad_size(amount=0, is_rain=True)
    assert size_rain == 13

    # حقائب ضخمة (>= 2000) -> القوة الكاملة
    size_huge = pool.determine_squad_size(amount=3500, is_rain=False)
    assert size_huge == 13

    # حقائب خفيفة (< 500) -> كتيبة خفيفة (بين 5 و 7)
    size_small = pool.determine_squad_size(amount=300, is_rain=False)
    assert 5 <= size_small <= 7

    # حقائب متوسطة (500 إلى 1500) -> كتيبة متوسطة (7 إلى 8)
    size_med = pool.determine_squad_size(amount=1000, is_rain=False)
    assert 7 <= size_med <= 8


@pytest.mark.anyio
async def test_account_pool_lifecycle(mock_accounts_file):
    """التحقق من فتح وإغلاق جلسات الأسطول بالتوازي."""
    pool = AccountPool()
    await pool.load(mock_accounts_file, "bot1", "bot2")

    with patch.object(pool._clients["bot1"], "open", new_callable=AsyncMock) as m_open1, \
         patch.object(pool._clients["bot2"], "open", new_callable=AsyncMock) as m_open2, \
         patch.object(pool._clients["bot1"], "close", new_callable=AsyncMock) as m_close1, \
         patch.object(pool._clients["bot2"], "close", new_callable=AsyncMock) as m_close2:

        await pool.open_all()
        m_open1.assert_awaited_once()
        m_open2.assert_awaited_once()

        await pool.close_all()
        m_close1.assert_awaited_once()
        m_close2.assert_awaited_once()


@pytest.mark.anyio
async def test_account_pool_status_report(mock_accounts_file):
    """التحقق من صحة بيانات تقرير حالة الأسطول."""
    pool = AccountPool()
    await pool.load(mock_accounts_file, "bot1", "bot2")
    pool.isolate("bot2", "test_ban")

    report = pool.status_report()
    assert report["total"] == 2
    assert report["active"] == 1
    assert report["isolated"]["bot2"] == "test_ban"
    assert len(report["bots"]) == 2


@pytest.mark.anyio
async def test_account_pool_sync_new_accounts(tmp_path):
    """التحقق من الرصد التلقائي للحسابات الجديدة وضمها للأسطول ديناميكياً."""
    import json
    data = {
        "accounts": {
            "bot1": {"enabled": True, "credentials": {"uid": 101, "token": "tok1"}},
        }
    }
    p = tmp_path / "accounts_sync.json"
    p.write_text(json.dumps(data), encoding="utf-8")

    pool = AccountPool()
    await pool.load(str(p))
    assert pool.total_count == 1
    assert "bot1" in pool._clients

    # إضافة bot_new في الملف
    data["accounts"]["bot_new"] = {"enabled": True, "credentials": {"uid": 102, "token": "tok2"}}
    p.write_text(json.dumps(data), encoding="utf-8")

    with patch.object(AsyncNikoClient, "open", new_callable=AsyncMock) as m_open:
        new_bots = await pool.sync_new_accounts(str(p))

        assert new_bots == ["bot_new"]
        assert pool.total_count == 2
        assert "bot_new" in pool._clients
        m_open.assert_awaited_once()


@pytest.mark.anyio
async def test_account_pool_sync_respects_cli_whitelist(tmp_path):
    """التحقق من أن مزامنة الحسابات تحترم القائمة المحددة في CLI ولا تسحب بقية الحسابات."""
    import json
    data = {
        "accounts": {
            "bot1": {"enabled": True, "credentials": {"uid": 101, "token": "tok1"}},
            "bot2": {"enabled": True, "credentials": {"uid": 102, "token": "tok2"}},
            "bot3": {"enabled": True, "credentials": {"uid": 103, "token": "tok3"}},
        }
    }
    p = tmp_path / "accounts_whitelist.json"
    p.write_text(json.dumps(data), encoding="utf-8")

    pool = AccountPool()
    # تشغيل بحساب محدد bot1 فقط
    await pool.load(str(p), "bot1")
    assert pool.total_count == 1
    assert "bot1" in pool._clients
    assert "bot2" not in pool._clients

    # فحص المزامنة -> يجب ألا يسحب bot2 أو bot3 لأن المستخدم قصر التشغيل على bot1
    new_bots = await pool.sync_new_accounts(str(p))
    assert new_bots == []
    assert pool.total_count == 1
    assert set(pool._clients.keys()) == {"bot1"}
