"""
tests/test_early_claim.py
اختبارات وحدة لنظام الاقتناص المبكر المتدرج (Split-Wave Early Claim) في SniperService.
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.account_pool import AccountPool
from src.domain.room import Packet
from src.services.sniper_service import SniperService


def _make_mock_bot(name: str, claim_amount: int = 50, msg_ok: bool = True) -> MagicMock:
    bot = MagicMock()
    bot.name = name

    claim_resp = MagicMock()
    claim_resp.ok.return_value = claim_amount > 0
    claim_resp.code = 200 if claim_amount > 0 else 30020101
    claim_resp.data = {"amount": claim_amount} if claim_amount > 0 else None
    claim_resp.message = "OK" if claim_amount > 0 else "exhausted"
    bot.receive_packet = AsyncMock(return_value=claim_resp)

    msg_resp = MagicMock()
    msg_resp.ok.return_value = msg_ok
    msg_resp.code = 200 if msg_ok else 3015203
    msg_resp.message = "OK" if msg_ok else "room public msg close"
    bot.send_room_message = AsyncMock(return_value=msg_resp)

    follow_resp = MagicMock()
    follow_resp.ok.return_value = True
    bot.follow_anchor = AsyncMock(return_value=follow_resp)

    rain_resp = MagicMock()
    rain_resp.ok.return_value = True
    bot.submit_rain = AsyncMock(return_value=rain_resp)

    return bot


def test_split_early_wave_ratio_and_bounds() -> None:
    """التحقق من تقسيم الكتيبة بنسبة 40% في الوضع الثابت مع بقاء بوت واحد على الأقل لكل موجة."""
    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool())
    sniper.early_claim_adaptive = False
    sniper.early_claim_ratio = 0.40
    sniper.early_claim_max_bots = 10
    sniper.early_claim_rotate_bots = False
    sniper.early_claim_fair_rotation = False

    squad = [_make_mock_bot(f"bot{i}") for i in range(1, 11)]
    early, normal = sniper._split_early_wave(squad)

    assert len(early) == 4
    assert len(normal) == 6
    assert {b.name for b in early} | {b.name for b in normal} == {b.name for b in squad}
    assert {b.name for b in early}.isdisjoint({b.name for b in normal})


def test_adaptive_early_claim_policy_scales_with_fleet() -> None:
    """التحقق من أن الموجة المبكرة تأخذ نصف البوتات الشغالة مع سقف أمان ونافذة توقيت مرنة."""
    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool())
    sniper.early_claim_adaptive = True
    sniper.early_claim_max_bots = 5
    sniper.early_lead_min_s = 0.9
    sniper.early_lead_max_s = 2.0

    c1, lmin1, lmax1 = sniper.compute_early_claim_policy(1, active_bots=1)
    assert c1 == 1 and 0.9 <= lmin1 <= lmax1 <= 1.5

    c3, lmin3, lmax3 = sniper.compute_early_claim_policy(3, active_bots=3)
    assert c3 == 1 and 0.9 <= lmin3 <= lmax3 <= 1.6

    c4, lmin4, lmax4 = sniper.compute_early_claim_policy(4, active_bots=4)
    assert c4 == 2 and 1.0 <= lmin4 <= lmax4 <= 1.8

    c6, lmin6, lmax6 = sniper.compute_early_claim_policy(6, active_bots=6)
    assert c6 == 3 and 1.0 <= lmin6 <= lmax6 <= 1.8

    c8, lmin8, lmax8 = sniper.compute_early_claim_policy(8, active_bots=8)
    assert c8 == 4 and 1.0 <= lmin8 <= lmax8 <= 2.0

    c14, lmin14, lmax14 = sniper.compute_early_claim_policy(14, active_bots=14)
    assert c14 == 5 and 1.1 <= lmin14 <= lmax14 <= 2.0


def test_fair_rotation_distributes_early_turns_evenly() -> None:
    """التحقق من أن التدوير العادل يمنح كل بوت شغال نصيباً متساوياً من الاستلام المبكر."""
    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool())
    sniper.early_claim_adaptive = True
    sniper.early_claim_fair_rotation = True

    squad = [_make_mock_bot(f"bot{i}") for i in range(1, 7)]  # 6 بوتات -> 3 مبكر في كل حقيبة (50%)
    for _ in range(6):  # 6 * 3 = 18 دور مبكر على 6 بوتات = 3 أدوار لكل بوت تماماً
        early, normal = sniper._split_early_wave(squad)
        assert len(early) == 3
        assert len(normal) == 3

    counts = [sniper._early_claim_counts[b.name] for b in squad]
    assert all(c == 3 for c in counts), f"توزيع غير متوازن: {counts}"


def test_split_early_wave_single_bot() -> None:
    """عند وجود بوت واحد فقط، ينطلق ضمن الموجة المبكرة."""
    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool())
    sniper.early_claim_ratio = 0.40

    squad = [_make_mock_bot("bot1")]
    early, normal = sniper._split_early_wave(squad)

    assert len(early) == 1
    assert early[0].name == "bot1"
    assert normal == []


@pytest.mark.asyncio
async def test_claim_packet_split_wave_timing_and_accounting() -> None:
    """التحقق من تنفيذ الموجة المبكرة قبل الصفر والموجة الثانية عند الصفر وتسجيل الأرباح."""
    timer = MagicMock()
    waited_targets: list[float] = []

    async def _fake_wait(open_in_seconds: float, fetch_time: float | None = None) -> float:
        waited_targets.append(open_in_seconds)
        return 0.0

    timer.wait_until_open = AsyncMock(side_effect=_fake_wait)

    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool(), timer=timer)
    sniper.early_claim_enabled = True
    sniper.early_claim_ratio = 0.40
    sniper.early_lead_min_s = 1.0
    sniper.early_lead_max_s = 2.0
    sniper.early_claim_rotate_bots = False
    sniper.double_recv_enabled = False

    squad = [_make_mock_bot(f"bot{i}", claim_amount=100) for i in range(1, 6)]
    packet = Packet(packet_id="pkt_early_001", source="normal", open_in=10.0, amount=1000, condition=0)

    with patch("src.services.sniper_service.get_stagger_delay", return_value=0.0), \
         patch.object(sniper, "_record_earning"):
        result = await sniper._claim_packet(
            squad,
            packet,
            room_id="r1",
            fetch_time=time.time(),
            use_early_split=True,
        )

    assert len(waited_targets) == 2
    assert 8.0 <= waited_targets[0] <= 9.0
    assert waited_targets[1] == 10.0
    assert 1.0 <= result.early_lead_s <= 2.0
    assert len(result.early_claimed_by) == 2
    assert len(result.claimed_by) == 5
    assert result.total_coins == 500


@pytest.mark.asyncio
async def test_claim_packet_split_wave_stops_normal_wave_if_exhausted() -> None:
    """إذا فرغت الحقيبة في الموجة المبكرة، لا تنطلق الموجة الثانية."""
    timer = MagicMock()
    timer.wait_until_open = AsyncMock(return_value=0.0)

    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=AccountPool(), timer=timer)
    sniper.early_claim_adaptive = False
    sniper.early_claim_ratio = 0.50
    sniper.early_claim_rotate_bots = False
    sniper.early_claim_fair_rotation = False
    sniper.double_recv_enabled = False

    # بوتات الموجة المبكرة تستلم 0 (نفاد الحقيبة)
    early_bots = [_make_mock_bot("bot1", claim_amount=0), _make_mock_bot("bot2", claim_amount=0)]
    normal_bots = [_make_mock_bot("bot3", claim_amount=100), _make_mock_bot("bot4", claim_amount=100)]
    squad = early_bots + normal_bots
    packet = Packet(packet_id="pkt_exh_001", source="normal", open_in=8.0, amount=200, condition=0)

    with patch("src.services.sniper_service.get_stagger_delay", return_value=0.0), \
         patch.object(sniper, "_record_earning"):
        result = await sniper._claim_packet(
            squad,
            packet,
            room_id="r2",
            fetch_time=time.time(),
            use_early_split=True,
        )

    assert result.total_coins == 0
    assert timer.wait_until_open.await_count == 1
    assert normal_bots[0].receive_packet.await_count == 0
    assert normal_bots[1].receive_packet.await_count == 0


@pytest.mark.asyncio
async def test_rain_pre_click_waits_until_early_lead_window() -> None:
    """عند وجود عداد قبل نزول المطر، يبدأ النقر الاستباقي قبل البداية بـ 1-2 ثانية."""
    from src.domain.room import RoomCandidate

    timer = MagicMock()
    waited_targets: list[float] = []

    async def _fake_wait(open_in_seconds: float, fetch_time: float | None = None) -> float:
        waited_targets.append(open_in_seconds)
        return 0.0

    timer.wait_until_open = AsyncMock(side_effect=_fake_wait)

    bot1 = _make_mock_bot("bot1")
    bot1.enter_room = AsyncMock(return_value=MagicMock(ok=lambda: True))
    bot1.leave_room = AsyncMock(return_value=MagicMock(ok=lambda: True))

    mock_pool = MagicMock(spec=AccountPool)
    mock_pool.active_count = 1
    mock_pool.determine_squad_size.return_value = 1
    mock_pool.get_squad.return_value = [bot1]

    sniper = SniperService(queue=asyncio.PriorityQueue(), pool=mock_pool, timer=timer)
    sniper.rain_pre_click_enabled = True
    sniper.rain_pre_click_lead_min_s = 1.0
    sniper.rain_pre_click_lead_max_s = 2.0

    rain_pkt = Packet(packet_id="rain_001", source="rain", open_in=10.0, amount=5000, condition=-1)
    cand = RoomCandidate(priority=0.0, room_id="r_rain_1", title="Rain Room", packets=[rain_pkt], discovered_at=time.time())

    with patch.object(sniper, "_enter_room", new_callable=AsyncMock), \
         patch.object(sniper, "_leave_room", new_callable=AsyncMock), \
         patch.object(sniper, "_claim_packet", new_callable=AsyncMock, return_value=MagicMock(total_coins=0)):
        await sniper._process_rain_strike(cand)

    assert len(waited_targets) == 1
    assert 8.0 <= waited_targets[0] <= 9.0
