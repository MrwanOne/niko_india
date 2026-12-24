"""
src/domain/room.py
نماذج النطاق الخاصة بالغرف والحقائب المحظوظة (Phase 3 — P3-1).
فصل منطق فحص وتحليل الحقائب عن الشبكة وحساب أولويات الاقتناص بدقة.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional, Set

from config.settings import get


# ─── نموذج الحقيبة المحظوظة ───────────────────────────────────────────────────

@dataclass(frozen=True)
class Packet:
    """
    يمثل حقيبة محظوظة واحدة (نشطة، في الانتظار، أو مطر).
    غير قابل للتعديل (immutable) لضمان الأمان في بيئات التزامن.
    """
    packet_id: str
    open_in: float                # ثوانٍ حتى الفتح (0.0 = مفتوحة أو مطر)
    amount: int                   # القيمة بالكوينز
    condition: int                # -1=مطر, 0=عام, 1=متابعة, 2=رسالة
    source: str                   # "active" | "pool" | "rain"
    remain_time: float = 600.0    # ثوانٍ متبقية لصلاحية الحقيبة
    sender_app_id: str = ""       # appId الخاص بالمرسل (لحقائب المتابعة)
    sender_user_id: str = ""      # userId الخاص بالمرسل
    is_received: bool = False

    @property
    def is_rain(self) -> bool:
        """هل الحقيبة من نوع مطر الكوينز؟"""
        return self.source == "rain" or self.condition == -1

    @property
    def is_follow(self) -> bool:
        """هل تشترط الحقيبة متابعة المضيف؟"""
        return self.condition == 1

    @property
    def is_message(self) -> bool:
        """هل تشترط الحقيبة إرسال رسالة في الشات العام؟"""
        return self.condition == 2

    @property
    def is_direct(self) -> bool:
        """هل الحقيبة عامة ومباشرة بدون شروط؟"""
        return self.condition == 0

    @property
    def cpm(self) -> float:
        """
        معدل القيمة لكل دقيقة انتظار (Coins Per Minute).
        تُستخدم كمعيار تفضيل اقتصادي للمقارنة بين الحقائب المختلفة.
        """
        wait_minutes = max(0.05, self.open_in / 60.0)
        return float(self.amount) / wait_minutes


# ─── نموذج الغرفة المرشحة ───────────────────────────────────────────────────

@dataclass(order=True)
class RoomCandidate:
    """
    غرفة تحتوي على حقائب مؤهلة للاقتناص.
    مرتبة تصاعدياً بحقل priority (الأصغر قيمة = الأعلى أولوية في PriorityQueue).
    """
    priority: float                               # مفتاح الترتيب الأساسي للطابور
    room_id: str = field(compare=False)
    title: str = field(compare=False, default="")
    online: int = field(compare=False, default=0)
    packets: list[Packet] = field(compare=False, default_factory=list)
    discovered_at: float = field(compare=False, default_factory=time.time)

    @property
    def top_packet(self) -> Optional[Packet]:
        """أفضل حقيبة في الغرفة (أول حقيبة في القائمة المرتبة)."""
        return self.packets[0] if self.packets else None

    @property
    def open_in(self) -> float:
        """العداد الزمني لأقرب حقيبة في الغرفة بالثواني."""
        pkt = self.top_packet
        return pkt.open_in if pkt else 999.0

    @staticmethod
    def compute_priority(packet: Packet) -> float:
        """
        حساب وزن الأولوية للحقيبة:
        - المطر: أولوية مطلقة (-1000 + open_s)
        - الحقائب الضخمة (>= 5000): تفضيل زمني بنسبة 60% (ضرب في 0.40)
        - الحقائب الكبيرة (>= 1000): تفضيل زمني بنسبة 30% (ضرب في 0.70)
        - الحقائب العادية: زمن الانتظار الفعلي
        """
        open_s = max(0.1, packet.open_in)
        if packet.is_rain:
            return -1000.0 + open_s
        if packet.amount >= 5000:
            return open_s * 0.40
        if packet.amount >= 1000:
            return open_s * 0.70
        return open_s

    @classmethod
    def from_api_response(
        cls,
        room: dict[str, Any],
        ongoing_data: dict[str, Any],
        claimed_ids: Set[str],
        closed_rooms: Set[str],
        cond_skip: Optional[Set[int]] = None,
    ) -> Optional["RoomCandidate"]:
        """
        تحليل بيانات الغرفة واستجابة queryOngoingRoomRedPacket وبناء كائن RoomCandidate.
        يقوم بفلترة الحقائب المستلمة، الشروط المتخطاة، والغرف المغلقة الشات.
        """
        room_id = str(room.get("roomId", ""))
        if not room_id:
            return None

        title = str(room.get("title", room.get("roomName", room_id)))
        online = int(room.get("numbers", room.get("onlineNumber", room.get("memberNum", 0))) or 0)

        data = ongoing_data or {}
        raw_packets: list[dict[str, Any]] = []

        # 1. الحقيبة النشطة حالياً
        pkt = data.get("redPacket")
        if isinstance(pkt, dict) and pkt.get("redPacketId"):
            raw_packets.append({**pkt, "_src": "active"})

        # 2. حقائب الانتظار (Pool)
        for pool_pkt in data.get("redPacketPool") or []:
            if isinstance(pool_pkt, dict) and pool_pkt.get("redPacketId"):
                raw_packets.append({**pool_pkt, "_src": "pool"})

        # 3. مطر الكوينز
        rain = data.get("redPacketRain")
        if isinstance(rain, dict) and rain.get("redPacketId"):
            raw_packets.append({**rain, "_src": "rain", "conditionType": -1})

        skip_conditions = cond_skip if cond_skip is not None else set(get("coordinator.cond_skip", [3]))

        valid_packets: list[Packet] = []
        for p in raw_packets:
            pid = str(p.get("redPacketId", ""))
            if not pid or pid in claimed_ids:
                continue
            if p.get("hasReceive"):
                continue

            cond = int(p.get("conditionType", 0))
            if cond in skip_conditions:
                continue

            # تخطي حقائب الرسائل في الغرف المعروفة بأن شاتها العام مغلق
            if cond == 2 and room_id in closed_rooms:
                continue

            src = str(p.get("_src", "active"))
            wait = p.get("redPacketWaitTime")
            remain = float(p.get("redPacketRemainTime", 600) or 600)

            # تخطي الحقائب منتهية الصلاحية تماماً
            if src != "rain" and remain <= 0:
                continue

            if src == "active":
                open_in = float(wait if wait is not None else 0.0)
            elif src == "pool":
                open_in = float(wait if wait is not None else 600.0)
            else:
                open_in = 0.0

            open_in = max(0.0, open_in)

            valid_packets.append(
                Packet(
                    packet_id=pid,
                    open_in=open_in,
                    amount=int(p.get("redPacketAmount", 0) or 0),
                    condition=cond,
                    source=src,
                    remain_time=remain,
                    sender_app_id=str(p.get("redPacketSendUserAppId", "")),
                    sender_user_id=str(p.get("redPacketSendUserId", "")),
                )
            )

        if not valid_packets:
            return None

        # فرز الحقائب داخل الغرفة: تقديم المطر دائماً، ثم الأقرب فتحاً
        valid_packets.sort(key=lambda b: (0 if b.is_rain else 1, b.open_in))
        best_priority = cls.compute_priority(valid_packets[0])

        return cls(
            priority=best_priority,
            room_id=room_id,
            title=title,
            online=online,
            packets=valid_packets,
        )
