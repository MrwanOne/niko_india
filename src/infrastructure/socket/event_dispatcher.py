"""
src/infrastructure/socket/event_dispatcher.py — موزع الأحداث اللحظية الفورية
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يستقبل أحداث حزم البث اللحظي (Push Events) عبر NikoSocketClient،
ويحولها فورياً إلى كائنات نطاق (Domain Objects: Packet, RoomCandidate)
لتمريرها إلى محرك الاقتناص SniperService أو طابور المرشحين في < 15ms.

الأكواد المدعومة:
  • 3015027 (RoomPocketAddMsg)      — إطلاق حقيبة حظ جديدة أو مطر
  • 3015024 (RoomPocketStartMsg)    — بدء العد التنازلي النهائي
  • 3015025 (RoomPocketEndMsg)      — انتهاء الحقيبة ونفاد العملات
  • 3015039 (RoomPocketRainResultMsg) — نتائج مطر الكوينز
  • 2400    (SocketLiveSendGift)    — إشعار إرسال الهدايا
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Optional, Union

from src.domain.room import Packet, RoomCandidate
from src.infrastructure.socket.packet_codec import SocketPacket
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.utils.logger import logger

# تعريف أكواد أحداث السوكت المستخرجة من Smali
EVENT_POCKET_START: int = 3015024        # RoomPocketStartMsg
EVENT_POCKET_END: int = 3015025          # RoomPocketEndMsg
EVENT_POCKET_ADD: int = 3015027          # RoomPocketAddMsg
EVENT_POCKET_PUBLIC: int = 3015028       # RoomPocketPublicMsg
EVENT_POCKET_RAIN_RESULT: int = 3015039  # RoomPocketRainResultMsg
EVENT_LIVE_SEND_GIFT: int = 2400         # SocketLiveSendGift
EVENT_ROOM_SEAT_INFO: int = 2302         # RoomSeatMsgInfo


class RealtimeEventDispatcher:
    """
    موزع الأحداث اللحظية وسيط بين عميل السوكت ومحركات الاقتناص والمسح.
    """

    def __init__(
        self,
        on_instant_strike: Optional[Callable[[RoomCandidate], None]] = None,
        on_candidate_discovered: Optional[Callable[[RoomCandidate], None]] = None,
        on_packet_expired: Optional[Callable[[str, str], None]] = None,
        on_gift_broadcast: Optional[Callable[[dict[str, Any]], None]] = None,
        on_dashboard_event: Optional[Callable[[str, dict[str, Any]], None]] = None,
    ) -> None:
        self.on_instant_strike = on_instant_strike
        self.on_candidate_discovered = on_candidate_discovered
        self.on_packet_expired = on_packet_expired
        self.on_gift_broadcast = on_gift_broadcast
        self.on_dashboard_event = on_dashboard_event

        # ذاكرة سريعة لمنع تكرار معالجة نفس الحقيبة (Packet ID -> Timestamp)
        self._seen_packets: dict[str, float] = {}
        self._ttl_seconds: float = 300.0  # 5 دقائق

    def attach_to_client(self, client: NikoSocketClient) -> None:
        """ربط الموزع بعميل السوكت للاستماع التلقائي لكافة أحداث الغرف."""
        client.on(EVENT_POCKET_ADD, self.handle_pocket_add)
        client.on(EVENT_POCKET_START, self.handle_pocket_start)
        client.on(EVENT_POCKET_END, self.handle_pocket_end)
        client.on(EVENT_POCKET_RAIN_RESULT, self.handle_rain_result)
        client.on(EVENT_LIVE_SEND_GIFT, self.handle_gift_event)

    def _cleanup_seen(self) -> None:
        """تنظيف المعرفات القديمة من ذاكرة التكرار."""
        now = time.time()
        expired = [pid for pid, ts in self._seen_packets.items() if now - ts > self._ttl_seconds]
        for pid in expired:
            self._seen_packets.pop(pid, None)

    def _emit_dashboard(self, event_type: str, data: dict[str, Any]) -> None:
        """بث حدث خام إلى جسر لوحة التحكم (M2.4) مع حماية تامة من أي أخطاء."""
        if not self.on_dashboard_event:
            return
        try:
            self.on_dashboard_event(event_type, data)
        except Exception as e:
            logger.warning(
                "RealtimeEventDispatcher: فشل بث حدث إلى لوحة التحكم",
                event_type=event_type,
                error=str(e),
            )

    def handle_pocket_add(self, packet: SocketPacket) -> None:
        """
        معالجة حدث نزول حقيبة حظ جديدة 3015027.
        إذا كانت فورية (open_in <= 0 أو مطر): ترسل فورياً لـ strike_rain_fast.
        إذا كانت ذات عد تنازلي: تدرج في طابور المرشحين.
        """
        data = packet.json_data or {}
        self._emit_dashboard("pocket_add", data)
        room_id = str(data.get("roomId", ""))
        packet_id = str(data.get("redPacketId") or data.get("id") or "")

        if not room_id or not packet_id:
            return

        # فحص التكرار
        self._cleanup_seen()
        if packet_id in self._seen_packets:
            return
        self._seen_packets[packet_id] = time.time()

        gold = int(data.get("gold") or data.get("amount") or 0)
        remain_time = float(data.get("remainTime") or data.get("openIn") or 0.0)
        is_rain = bool(data.get("isRain", False)) or (remain_time <= 0 and gold > 0)
        condition = int(data.get("condition", -1 if is_rain else 0))

        domain_packet = Packet(
            packet_id=packet_id,
            open_in=remain_time,
            amount=gold,
            condition=condition,
            source="socket_rain" if is_rain else "socket_active",
            remain_time=float(data.get("expireTime", 600.0)),
        )

        candidate = RoomCandidate(
            priority=remain_time,
            room_id=room_id,
            title=str(data.get("roomTitle", f"Room-{room_id}")),
            online=int(data.get("onlineCount", 0)),
            packets=[domain_packet],
        )

        logger.info(
            f"⚡ [السوكت اللحظي] رصد صندوق جديد في الغرفة {room_id}: "
            f"ID={packet_id} | كوينز={gold} | عداد={remain_time:.1f}s | مطر={is_rain}"
        )

        # مسار الاقتناص الفوري الصاعق (< 15ms)
        if is_rain or remain_time <= 0:
            if self.on_instant_strike:
                self.on_instant_strike(candidate)
        else:
            # مسار إدراج المرشح المجدول في طابور الأولوية
            if self.on_candidate_discovered:
                self.on_candidate_discovered(candidate)

    def handle_pocket_start(self, packet: SocketPacket) -> None:
        """معالجة حدث بدء العد التنازلي النهائي 3015024."""
        data = packet.json_data or {}
        self._emit_dashboard("pocket_start", data)
        room_id = str(data.get("roomId", ""))
        packet_id = str(data.get("redPacketId", ""))
        remain_time = float(data.get("remainTime", 0.0))

        logger.info(
            f"⏱️ [السوكت اللحظي] انطلاق العد التنازلي للصندوق {packet_id} في الغرفة {room_id} (متبقي {remain_time:.1f}s)"
        )

    def handle_pocket_end(self, packet: SocketPacket) -> None:
        """معالجة حدث انتهاء الصندوق 3015025 ونفاد رصيده."""
        data = packet.json_data or {}
        self._emit_dashboard("pocket_end", data)
        room_id = str(data.get("roomId", ""))
        packet_id = str(data.get("redPacketId", ""))

        if self.on_packet_expired and room_id and packet_id:
            self.on_packet_expired(room_id, packet_id)

    def handle_rain_result(self, packet: SocketPacket) -> None:
        """معالجة نتائج مطر الكوينز 3015039."""
        data = packet.json_data or {}
        self._emit_dashboard("rain_result", data)
        room_id = str(data.get("roomId", ""))
        total_gold = data.get("totalGold", 0)
        winner_count = len(data.get("userList", []))

        logger.info(
            f"🌧️ [السوكت اللحظي] اختتام مطر الكوينز في الغرفة {room_id}: "
            f"إجمالي العملات={total_gold} | عدد الفائزين={winner_count}"
        )

    def handle_gift_event(self, packet: SocketPacket) -> None:
        """معالجة حدث بث إرسال هدية 2400."""
        data = packet.json_data or {}
        self._emit_dashboard("gift_broadcast", data)
        if self.on_gift_broadcast:
            self.on_gift_broadcast(data)
