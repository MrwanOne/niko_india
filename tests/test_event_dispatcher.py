"""
tests/test_event_dispatcher.py — اختبارات موزع الأحداث اللحظية
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من توجيه أحداث السوكت اللحظية ومسار الاقتناص السريع ومنع التكرار.
"""

from __future__ import annotations

import pytest
from typing import Any

from src.infrastructure.socket.event_dispatcher import (
    RealtimeEventDispatcher,
    EVENT_POCKET_ADD,
    EVENT_POCKET_START,
    EVENT_POCKET_END,
    EVENT_POCKET_RAIN_RESULT,
    EVENT_LIVE_SEND_GIFT,
)
from src.infrastructure.socket.packet_codec import SocketPacket, OP_PUSH_FROM_SERVER
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.domain.room import RoomCandidate


class TestRealtimeEventDispatcher:
    """اختبارات موزع الأحداث اللحظية."""

    def test_instant_rain_strike_trigger(self) -> None:
        """اختبار أن الصندوق الفوري أو المطر (open_in <= 0) يوجه لمسار الاقتناص الصاعق فوراً."""
        strikes: list[RoomCandidate] = []
        candidates: list[RoomCandidate] = []

        dispatcher = RealtimeEventDispatcher(
            on_instant_strike=lambda cand: strikes.append(cand),
            on_candidate_discovered=lambda cand: candidates.append(cand),
        )

        packet = SocketPacket(
            code=OP_PUSH_FROM_SERVER,
            seq_id=1,
            json_data={
                "msgType": EVENT_POCKET_ADD,
                "roomId": 2433052,
                "redPacketId": "pk_instant_rain",
                "gold": 1000,
                "remainTime": 0,
                "isRain": True,
            },
        )

        dispatcher.handle_pocket_add(packet)

        assert len(strikes) == 1
        assert len(candidates) == 0

        strike_cand = strikes[0]
        assert strike_cand.room_id == "2433052"
        assert len(strike_cand.packets) == 1
        top_pkt = strike_cand.top_packet
        assert top_pkt is not None
        assert top_pkt.packet_id == "pk_instant_rain"
        assert top_pkt.amount == 1000
        assert top_pkt.open_in == 0.0

    def test_scheduled_packet_to_candidate_queue(self) -> None:
        """اختبار أن الصندوق ذي العد التنازلي (> 0s) يوجه لطابور المرشحين المجدول."""
        strikes: list[RoomCandidate] = []
        candidates: list[RoomCandidate] = []

        dispatcher = RealtimeEventDispatcher(
            on_instant_strike=lambda cand: strikes.append(cand),
            on_candidate_discovered=lambda cand: candidates.append(cand),
        )

        packet = SocketPacket(
            code=OP_PUSH_FROM_SERVER,
            seq_id=2,
            json_data={
                "msgType": EVENT_POCKET_ADD,
                "roomId": 987654,
                "redPacketId": "pk_countdown_bag",
                "gold": 500,
                "remainTime": 25.0,
                "isRain": False,
            },
        )

        dispatcher.handle_pocket_add(packet)

        assert len(strikes) == 0
        assert len(candidates) == 1

        cand = candidates[0]
        assert cand.room_id == "987654"
        assert cand.priority == 25.0
        assert cand.top_packet is not None
        assert cand.top_packet.open_in == 25.0

    def test_duplicate_packets_deduplication(self) -> None:
        """اختبار منع تكرار معالجة نفس الحزمة عند بثها عدة مرات."""
        strikes: list[RoomCandidate] = []
        dispatcher = RealtimeEventDispatcher(
            on_instant_strike=lambda cand: strikes.append(cand),
        )

        packet = SocketPacket(
            code=OP_PUSH_FROM_SERVER,
            seq_id=3,
            json_data={
                "msgType": EVENT_POCKET_ADD,
                "roomId": 111111,
                "redPacketId": "pk_duplicate_test",
                "gold": 300,
                "remainTime": 0,
            },
        )

        dispatcher.handle_pocket_add(packet)
        dispatcher.handle_pocket_add(packet)
        dispatcher.handle_pocket_add(packet)

        assert len(strikes) == 1

    def test_packet_end_callback(self) -> None:
        """اختبار استدعاء إشعار انتهاء الصندوق."""
        ended: list[tuple[str, str]] = []
        dispatcher = RealtimeEventDispatcher(
            on_packet_expired=lambda r, p: ended.append((r, p)),
        )

        packet = SocketPacket(
            code=OP_PUSH_FROM_SERVER,
            seq_id=4,
            json_data={
                "msgType": EVENT_POCKET_END,
                "roomId": 333333,
                "redPacketId": "pk_finished",
            },
        )

        dispatcher.handle_pocket_end(packet)
        assert len(ended) == 1
        assert ended[0] == ("333333", "pk_finished")

    def test_gift_broadcast_callback(self) -> None:
        """اختبار استقبال وتوزيع حدث إرسال الهدية."""
        gifts: list[dict[str, Any]] = []
        dispatcher = RealtimeEventDispatcher(
            on_gift_broadcast=lambda g: gifts.append(g),
        )

        packet = SocketPacket(
            code=OP_PUSH_FROM_SERVER,
            seq_id=5,
            json_data={
                "msgType": EVENT_LIVE_SEND_GIFT,
                "sender": "VIPUser",
                "giftName": "Castle",
                "count": 1,
            },
        )

        dispatcher.handle_gift_event(packet)
        assert len(gifts) == 1
        assert gifts[0]["giftName"] == "Castle"

    def test_attach_to_client(self) -> None:
        """اختبار ربط الموزع بالعميل وتسجيل كافة معالجات الأحداث."""
        dispatcher = RealtimeEventDispatcher()
        client = NikoSocketClient(
            bot_name="test_bot",
            user_id="1",
            token="tok",
            device_id="dev",
            auto_reconnect=False,
        )

        dispatcher.attach_to_client(client)

        assert EVENT_POCKET_ADD in client._event_handlers
        assert EVENT_POCKET_START in client._event_handlers
        assert EVENT_POCKET_END in client._event_handlers
        assert EVENT_POCKET_RAIN_RESULT in client._event_handlers
        assert EVENT_LIVE_SEND_GIFT in client._event_handlers
