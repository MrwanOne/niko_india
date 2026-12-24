"""
src/services/lucky_telemetry.py — محرك مراقبة وتحليل تخزين هدايا الحظ (Lucky Pool Telemetry)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
خدمة رصد صامتة (Passive Telemetry) تستقبل أحداث السوكت اللحظية:
  • 2400 (SocketLiveSendGift)     — كل هدية تُرسل داخل الغرف المراقَبة
  • 2415 (SocketRewardComboBean)  — إشعارات الجوائز الكبرى للكومبو

وتصنّف هدايا الحظ بدقة مطابقة لكود أندرويد (AppGiftKt.java / SocketLiveSendGift.java):
  • luckyGiftType == 1 → العلامة الصفراء (Yellow / Coin Rebate — هدايا التخزين)
  • luckyGiftType == 0 → العلامة الخضراء (Green / High Multiplier — هدايا الأضعاف 100x/500x/1000x)
  • luckyGiftType == -1 → هدية عادية (ليست هدية حظ)

تقوم الخدمة بحساب صافي التخزين (Net Stored = Spent - Rebate) لكل غرفة ولكل هدية
وبشكل عالمي، وتلتقط لقطة (Snapshot) عند كل ضربة كبرى (Big Hit) لتحليل العتبة الحقيقية
والفترة الزمنية بين الضربات (Cooldown) وتحديد ما إذا كان التخزين على مستوى الغرفة أم مشتركاً.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional

from src.infrastructure.socket.packet_codec import SocketPacket
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.utils.logger import logger

EVENT_LIVE_SEND_GIFT: int = 2400
EVENT_REWARD_COMBO: int = 2415

LUCKY_TYPE_NORMAL: int = -1
LUCKY_TYPE_GREEN: int = 0   # العلامة الخضراء: أضعاف عالية (طاوة، مروحة، شواء، فراولة...)
LUCKY_TYPE_YELLOW: int = 1  # العلامة الصفراء: استرداد كوينز متكرر (بط، ورد أصفر...)


def _safe_int(val: Any, default: int = 0) -> int:
    """تحويل آمن إلى عدد صحيح."""
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def _safe_bool(val: Any) -> Optional[bool]:
    """تحويل آمن إلى قيمة منطقية أو None."""
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    return None


def unwrap_push_payload(data: dict[str, Any]) -> dict[str, Any]:
    """
    فك تغليف حزمة PushMessage الرسمية (com.socket.cn.message.PushMessage):
      {"msgId": "...", "msgType": 2400, "content": "{...JSON فعلي...}"}
    إذا كان القاموس مفكوكاً مسبقاً (بدون حقل content)، يُعاد كما هو.
    """
    if not isinstance(data, dict):
        return {}
    content = data.get("content")
    if isinstance(content, dict):
        return content
    if isinstance(content, str) and content.strip().startswith("{"):
        try:
            inner = json.loads(content)
            if isinstance(inner, dict):
                return inner
        except (ValueError, TypeError):
            pass
    return data


def parse_lucky_gift_type(goods_extra: Any) -> int:
    """
    استخراج قيمة luckyGiftType من حقل goodsExtra بنفس منطق SocketLiveSendGift.java:
      -1 → ليست هدية حظ
       0 → هدية حظ خضراء (أضعاف كبيرة)
       1 → هدية حظ صفراء (استرداد كوينز)
    """
    if not goods_extra:
        return LUCKY_TYPE_NORMAL
    if isinstance(goods_extra, dict):
        return _safe_int(goods_extra.get("luckyGiftType", LUCKY_TYPE_NORMAL), LUCKY_TYPE_NORMAL)
    if isinstance(goods_extra, str):
        try:
            parsed = json.loads(goods_extra)
            if isinstance(parsed, dict) and "luckyGiftType" in parsed:
                return _safe_int(parsed.get("luckyGiftType"), LUCKY_TYPE_NORMAL)
        except (ValueError, TypeError):
            return LUCKY_TYPE_NORMAL
    return LUCKY_TYPE_NORMAL


@dataclass(frozen=True)
class LuckyGiftEvent:
    """نموذج حدث إرسال هدية مُحلَّل من حزمة السوكت 2400 (SocketLiveSendGift)."""

    timestamp: float
    room_id: str
    sender_user_id: str
    sender_nickname: str
    goods_id: int
    goods_name: str
    goods_num: int
    lucky_gift_type: int
    total_price: int
    total_rebate: int
    total_time: int
    multiplier: int
    biggest: bool
    receiver_count: int
    send_type: int
    new_user: Optional[bool] = None
    new_charge: Optional[bool] = None

    @property
    def is_lucky_gift(self) -> bool:
        """هل هذه هدية حظ (صفراء أو خضراء)."""
        return self.lucky_gift_type != LUCKY_TYPE_NORMAL

    @property
    def is_yellow(self) -> bool:
        """هل هي هدية حظ صفراء (استرداد كوينز / تخزين)."""
        return self.lucky_gift_type == LUCKY_TYPE_YELLOW

    @property
    def is_green(self) -> bool:
        """هل هي هدية حظ خضراء (مضاعفات عالية 100x/500x/1000x)."""
        return self.lucky_gift_type == LUCKY_TYPE_GREEN

    @property
    def gift_color(self) -> str:
        """تصنيف نصي للون علامة الهدية."""
        if self.lucky_gift_type == LUCKY_TYPE_GREEN:
            return "green"
        if self.lucky_gift_type == LUCKY_TYPE_YELLOW:
            return "yellow"
        return "normal"

    @property
    def effective_multiplier(self) -> int:
        """أعلى مضاعف فعلي ظاهر في الحدث."""
        return max(self.total_time, self.multiplier)

    @property
    def net_flow(self) -> int:
        """صافي التدفق الداخل للحوض من هذه الهدية (المدفوع - المرتجع)."""
        return self.total_price - self.total_rebate

    @classmethod
    def from_socket_dict(
        cls,
        data: dict[str, Any],
        *,
        fallback_room_id: str = "",
        timestamp: Optional[float] = None,
    ) -> "LuckyGiftEvent":
        """إنشاء LuckyGiftEvent من قاموس JSON الخام لحدث السوكت 2400."""
        data = unwrap_push_payload(data)
        room_id = str(data.get("roomId") or fallback_room_id or "")
        receivers = data.get("receiverNameList")
        if isinstance(receivers, list) and len(receivers) > 0:
            receiver_count = len(receivers)
        else:
            receiver_count = 1

        lucky_type = parse_lucky_gift_type(data.get("goodsExtra") or data.get("extra"))

        return cls(
            timestamp=timestamp if timestamp is not None else time.time(),
            room_id=room_id,
            sender_user_id=str(data.get("senderUserId") or ""),
            sender_nickname=str(data.get("senderNickName") or ""),
            goods_id=_safe_int(data.get("goodsId")),
            goods_name=str(data.get("goodsName") or f"Gift-{data.get('goodsId', '?')}"),
            goods_num=max(1, _safe_int(data.get("goodsNum"), 1)),
            lucky_gift_type=lucky_type,
            total_price=_safe_int(data.get("totalPrice")),
            total_rebate=_safe_int(data.get("totalRebate")),
            total_time=_safe_int(data.get("totalTime")),
            multiplier=_safe_int(data.get("multiplier")),
            biggest=bool(data.get("biggest", False)),
            receiver_count=receiver_count,
            send_type=_safe_int(data.get("sendType")),
            new_user=_safe_bool(data.get("newUser")),
            new_charge=_safe_bool(data.get("newCharge")),
        )


@dataclass(frozen=True)
class ComboRewardEvent:
    """نموذج حدث إشعار الكومبو الفائز 2415 (SocketRewardComboBean)."""

    timestamp: float
    room_id: str
    user_id: str
    nickname: str
    gift_id: str
    gift_num: int
    bonus: int

    @classmethod
    def from_socket_dict(
        cls,
        data: dict[str, Any],
        *,
        fallback_room_id: str = "",
        timestamp: Optional[float] = None,
    ) -> "ComboRewardEvent":
        """إنشاء ComboRewardEvent من قاموس JSON الخام لحدث السوكت 2415."""
        data = unwrap_push_payload(data)
        return cls(
            timestamp=timestamp if timestamp is not None else time.time(),
            room_id=str(data.get("roomId") or fallback_room_id or ""),
            user_id=str(data.get("userId") or ""),
            nickname=str(data.get("nickname") or ""),
            gift_id=str(data.get("giftId") or ""),
            gift_num=_safe_int(data.get("giftNum")),
            bonus=_safe_int(data.get("bonus")),
        )


@dataclass
class GiftStats:
    """إحصائيات تراكمية لهدية حظ محددة (حسب goodsId)."""

    goods_id: int
    goods_name: str
    gift_color: str
    events_count: int = 0
    total_qty: int = 0
    total_spent: int = 0
    total_rebate: int = 0
    max_multiplier: int = 0
    big_hits_count: int = 0
    last_big_hit_ts: float = 0.0

    @property
    def net_stored(self) -> int:
        """صافي الكوينز المحتجزة من هذه الهدية."""
        return self.total_spent - self.total_rebate

    @property
    def rtp_percent(self) -> float:
        """نسبة الاسترداد المئوية (RTP%)."""
        if self.total_spent <= 0:
            return 0.0
        return (self.total_rebate / self.total_spent) * 100.0


@dataclass
class RoomPoolState:
    """حالة التخزين الحية لغرفة محددة (أو للحوض العالمي)."""

    room_id: str
    room_title: str = ""
    first_event_ts: float = 0.0
    last_event_ts: float = 0.0

    # إحصائيات العلامة الصفراء (التخزين)
    yellow_events: int = 0
    yellow_qty: int = 0
    yellow_spent: int = 0
    yellow_rebate: int = 0

    # إحصائيات العلامة الخضراء (الأضعاف الكبيرة)
    green_events: int = 0
    green_qty: int = 0
    green_spent: int = 0
    green_rebate: int = 0

    # مؤشرات الضربات الكبرى والتخزين منذ آخر ضربة كبرى
    big_hits_count: int = 0
    max_multiplier: int = 0
    last_big_hit_ts: float = 0.0
    last_big_hit_multiplier: int = 0
    last_big_hit_gift_name: str = ""

    net_stored_since_last_big_hit: int = 0
    yellow_stored_since_last_big_hit: int = 0
    yellow_spent_since_last_big_hit: int = 0

    # خط أساس تاريخي قبل دخول المراقب (من queryRankList4LuckyGift / queryRoomContributionList)
    pre_entry_lucky_exp: int = 0
    pre_entry_room_score: int = 0
    rank_reset_seconds: float = 0.0

    # تنبيهات
    hot_alert_triggered: bool = False

    # إحصائيات فرعية لكل هدية داخل الغرفة
    per_gift: dict[int, GiftStats] = field(default_factory=dict)

    @property
    def yellow_net_stored(self) -> int:
        """صافي التخزين من الهدايا الصفراء."""
        return self.yellow_spent - self.yellow_rebate

    @property
    def green_net_stored(self) -> int:
        """صافي التدفق من الهدايا الخضراء."""
        return self.green_spent - self.green_rebate

    @property
    def total_spent(self) -> int:
        """إجمالي الإنفاق على هدايا الحظ (صفراء + خضراء)."""
        return self.yellow_spent + self.green_spent

    @property
    def total_rebate(self) -> int:
        """إجمالي الاسترداد من هدايا الحظ."""
        return self.yellow_rebate + self.green_rebate

    @property
    def net_stored(self) -> int:
        """صافي التخزين الكلي في الغرفة."""
        return self.total_spent - self.total_rebate

    @property
    def rtp_percent(self) -> float:
        """نسبة الاسترداد الكلية للغرفة."""
        if self.total_spent <= 0:
            return 0.0
        return (self.total_rebate / self.total_spent) * 100.0


@dataclass(frozen=True)
class BigHitSnapshot:
    """لقطة لحظية لحالة التخزين قبل خروج ضربة كبرى (100x+ / 500x+ / 1000x+)."""

    timestamp: float
    room_id: str
    sender_user_id: str
    sender_nickname: str
    goods_id: int
    goods_name: str
    gift_color: str
    goods_num: int
    receiver_count: int
    total_price: int
    total_rebate: int
    effective_multiplier: int
    room_net_stored_before: int
    room_yellow_stored_before: int
    room_since_last_hit_stored: int
    room_yellow_since_last_hit_stored: int
    global_net_stored_before: int
    global_since_last_hit_stored: int
    seconds_since_last_room_hit: Optional[float]
    seconds_since_last_gift_hit: Optional[float]


class LuckyTelemetryStore:
    """
    مخزن SQLite (بوضع WAL) لتخزين كافة أحداث هدايا الحظ ولقطات الضربات الكبرى
    وتوليد تقارير تحليلية دقيقة حول عتبة التخزين وأداء كل هدية.
    """

    def __init__(self, db_path: str = "data/lucky_telemetry.db") -> None:
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS lucky_gift_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    room_id TEXT NOT NULL,
                    sender_user_id TEXT NOT NULL,
                    sender_nickname TEXT NOT NULL,
                    goods_id INTEGER NOT NULL,
                    goods_name TEXT NOT NULL,
                    goods_num INTEGER NOT NULL,
                    lucky_gift_type INTEGER NOT NULL,
                    gift_color TEXT NOT NULL,
                    total_price INTEGER NOT NULL,
                    total_rebate INTEGER NOT NULL,
                    total_time INTEGER NOT NULL,
                    multiplier INTEGER NOT NULL,
                    biggest INTEGER NOT NULL,
                    receiver_count INTEGER NOT NULL,
                    send_type INTEGER NOT NULL,
                    new_user INTEGER,
                    new_charge INTEGER,
                    room_net_stored_before INTEGER NOT NULL,
                    room_yellow_stored_before INTEGER NOT NULL,
                    global_net_stored_before INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_lge_room_ts
                    ON lucky_gift_events (room_id, ts);
                CREATE INDEX IF NOT EXISTS idx_lge_goods_ts
                    ON lucky_gift_events (goods_id, ts);
                CREATE INDEX IF NOT EXISTS idx_lge_color_ts
                    ON lucky_gift_events (gift_color, ts);

                CREATE TABLE IF NOT EXISTS big_hit_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    room_id TEXT NOT NULL,
                    sender_user_id TEXT NOT NULL,
                    sender_nickname TEXT NOT NULL,
                    goods_id INTEGER NOT NULL,
                    goods_name TEXT NOT NULL,
                    gift_color TEXT NOT NULL,
                    goods_num INTEGER NOT NULL,
                    receiver_count INTEGER NOT NULL,
                    total_price INTEGER NOT NULL,
                    total_rebate INTEGER NOT NULL,
                    effective_multiplier INTEGER NOT NULL,
                    room_net_stored_before INTEGER NOT NULL,
                    room_yellow_stored_before INTEGER NOT NULL,
                    room_since_last_hit_stored INTEGER NOT NULL,
                    room_yellow_since_last_hit_stored INTEGER NOT NULL,
                    global_net_stored_before INTEGER NOT NULL,
                    global_since_last_hit_stored INTEGER NOT NULL,
                    seconds_since_last_room_hit REAL,
                    seconds_since_last_gift_hit REAL
                );

                CREATE INDEX IF NOT EXISTS idx_bhs_room_ts
                    ON big_hit_snapshots (room_id, ts);
                CREATE INDEX IF NOT EXISTS idx_bhs_mult
                    ON big_hit_snapshots (effective_multiplier);

                CREATE TABLE IF NOT EXISTS combo_reward_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    room_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    nickname TEXT NOT NULL,
                    gift_id TEXT NOT NULL,
                    gift_num INTEGER NOT NULL,
                    bonus INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cre_room_ts
                    ON combo_reward_events (room_id, ts);
                """
            )

    def insert_gift_event(
        self,
        event: LuckyGiftEvent,
        *,
        room_net_stored_before: int,
        room_yellow_stored_before: int,
        global_net_stored_before: int,
    ) -> None:
        """حفظ حدث هدية حظ (2400) مع حالة التخزين اللحظية قبل الحدث."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO lucky_gift_events (
                    ts, room_id, sender_user_id, sender_nickname,
                    goods_id, goods_name, goods_num, lucky_gift_type, gift_color,
                    total_price, total_rebate, total_time, multiplier, biggest,
                    receiver_count, send_type, new_user, new_charge,
                    room_net_stored_before, room_yellow_stored_before, global_net_stored_before
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.timestamp,
                    event.room_id,
                    event.sender_user_id,
                    event.sender_nickname,
                    event.goods_id,
                    event.goods_name,
                    event.goods_num,
                    event.lucky_gift_type,
                    event.gift_color,
                    event.total_price,
                    event.total_rebate,
                    event.total_time,
                    event.multiplier,
                    1 if event.biggest else 0,
                    event.receiver_count,
                    event.send_type,
                    None if event.new_user is None else (1 if event.new_user else 0),
                    None if event.new_charge is None else (1 if event.new_charge else 0),
                    room_net_stored_before,
                    room_yellow_stored_before,
                    global_net_stored_before,
                ),
            )

    def insert_big_hit(self, snap: BigHitSnapshot) -> None:
        """حفظ لقطة ضربة كبرى لتحليل عتبات التخزين والتهدئة."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO big_hit_snapshots (
                    ts, room_id, sender_user_id, sender_nickname,
                    goods_id, goods_name, gift_color, goods_num, receiver_count,
                    total_price, total_rebate, effective_multiplier,
                    room_net_stored_before, room_yellow_stored_before,
                    room_since_last_hit_stored, room_yellow_since_last_hit_stored,
                    global_net_stored_before, global_since_last_hit_stored,
                    seconds_since_last_room_hit, seconds_since_last_gift_hit
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap.timestamp,
                    snap.room_id,
                    snap.sender_user_id,
                    snap.sender_nickname,
                    snap.goods_id,
                    snap.goods_name,
                    snap.gift_color,
                    snap.goods_num,
                    snap.receiver_count,
                    snap.total_price,
                    snap.total_rebate,
                    snap.effective_multiplier,
                    snap.room_net_stored_before,
                    snap.room_yellow_stored_before,
                    snap.room_since_last_hit_stored,
                    snap.room_yellow_since_last_hit_stored,
                    snap.global_net_stored_before,
                    snap.global_since_last_hit_stored,
                    snap.seconds_since_last_room_hit,
                    snap.seconds_since_last_gift_hit,
                ),
            )

    def insert_combo_reward(self, event: ComboRewardEvent) -> None:
        """حفظ حدث إشعار الكومبو الفائز (2415)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO combo_reward_events (
                    ts, room_id, user_id, nickname, gift_id, gift_num, bonus
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.timestamp,
                    event.room_id,
                    event.user_id,
                    event.nickname,
                    event.gift_id,
                    event.gift_num,
                    event.bonus,
                ),
            )

    def generate_analysis_report(self, room_id: Optional[str] = None) -> dict[str, Any]:
        """
        توليد تقرير تحليلي شامل من البيانات المسجلة في SQLite:
          - ملخص عام (عدد الأحداث، الإنفاق، الاسترداد، RTP، عدد الضربات الكبرى)
          - ملخص لكل غرفة (صفراء vs خضراء، صافي التخزين، الضربات الكبرى)
          - ملخص لكل هدية حظ (أعلى مضاعف، متوسط التهدئة بين الضربات الكبرى)
          - تحليل عتبات التخزين قبل ضربات 100x+ و 500x+
        """
        where_clause = "WHERE room_id = ?" if room_id else ""
        params: tuple[Any, ...] = (room_id,) if room_id else ()

        with self._connect() as conn:
            overview_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_events,
                    COALESCE(SUM(CASE WHEN gift_color = 'yellow' THEN total_price ELSE 0 END), 0) AS yellow_spent,
                    COALESCE(SUM(CASE WHEN gift_color = 'yellow' THEN total_rebate ELSE 0 END), 0) AS yellow_rebate,
                    COALESCE(SUM(CASE WHEN gift_color = 'green' THEN total_price ELSE 0 END), 0) AS green_spent,
                    COALESCE(SUM(CASE WHEN gift_color = 'green' THEN total_rebate ELSE 0 END), 0) AS green_rebate,
                    COALESCE(MAX(MAX(total_time, multiplier)), 0) AS max_multiplier
                FROM lucky_gift_events
                {where_clause}
                """,
                params,
            ).fetchone()

            room_rows = conn.execute(
                f"""
                SELECT
                    room_id,
                    COUNT(*) AS events_count,
                    COALESCE(SUM(CASE WHEN gift_color = 'yellow' THEN total_price ELSE 0 END), 0) AS yellow_spent,
                    COALESCE(SUM(CASE WHEN gift_color = 'yellow' THEN total_rebate ELSE 0 END), 0) AS yellow_rebate,
                    COALESCE(SUM(CASE WHEN gift_color = 'green' THEN total_price ELSE 0 END), 0) AS green_spent,
                    COALESCE(SUM(CASE WHEN gift_color = 'green' THEN total_rebate ELSE 0 END), 0) AS green_rebate,
                    COALESCE(MAX(MAX(total_time, multiplier)), 0) AS max_multiplier
                FROM lucky_gift_events
                {where_clause}
                GROUP BY room_id
                ORDER BY (yellow_spent + green_spent) DESC
                """,
                params,
            ).fetchall()

            gift_rows = conn.execute(
                f"""
                SELECT
                    goods_id,
                    goods_name,
                    gift_color,
                    COUNT(*) AS events_count,
                    COALESCE(SUM(goods_num * receiver_count), 0) AS total_draws,
                    COALESCE(SUM(total_price), 0) AS total_spent,
                    COALESCE(SUM(total_rebate), 0) AS total_rebate,
                    COALESCE(MAX(MAX(total_time, multiplier)), 0) AS max_multiplier
                FROM lucky_gift_events
                {where_clause}
                GROUP BY goods_id, goods_name, gift_color
                ORDER BY max_multiplier DESC, total_spent DESC
                """,
                params,
            ).fetchall()

            big_hit_rows = conn.execute(
                f"""
                SELECT *
                FROM big_hit_snapshots
                {where_clause}
                ORDER BY ts DESC
                """,
                params,
            ).fetchall()

        def _summarize_tier(rows: list[sqlite3.Row], min_mult: int) -> dict[str, Any]:
            tier = [r for r in rows if int(r["effective_multiplier"]) >= min_mult]
            if not tier:
                return {"count": 0}
            room_stored = [int(r["room_since_last_hit_stored"]) for r in tier]
            yellow_stored = [int(r["room_yellow_since_last_hit_stored"]) for r in tier]
            global_stored = [int(r["global_since_last_hit_stored"]) for r in tier]
            room_cd = [float(r["seconds_since_last_room_hit"]) for r in tier if r["seconds_since_last_room_hit"] is not None]
            gift_cd = [float(r["seconds_since_last_gift_hit"]) for r in tier if r["seconds_since_last_gift_hit"] is not None]
            return {
                "count": len(tier),
                "avg_room_stored_before": round(sum(room_stored) / len(room_stored), 1),
                "min_room_stored_before": min(room_stored),
                "max_room_stored_before": max(room_stored),
                "avg_yellow_stored_before": round(sum(yellow_stored) / len(yellow_stored), 1),
                "avg_global_stored_before": round(sum(global_stored) / len(global_stored), 1),
                "avg_room_cooldown_s": round(sum(room_cd) / len(room_cd), 1) if room_cd else None,
                "avg_gift_cooldown_s": round(sum(gift_cd) / len(gift_cd), 1) if gift_cd else None,
            }

        yellow_spent = int(overview_row["yellow_spent"]) if overview_row else 0
        yellow_rebate = int(overview_row["yellow_rebate"]) if overview_row else 0
        green_spent = int(overview_row["green_spent"]) if overview_row else 0
        green_rebate = int(overview_row["green_rebate"]) if overview_row else 0
        total_spent = yellow_spent + green_spent
        total_rebate = yellow_rebate + green_rebate

        rooms_summary: list[dict[str, Any]] = []
        for r in room_rows:
            ys, yr = int(r["yellow_spent"]), int(r["yellow_rebate"])
            gs, gr = int(r["green_spent"]), int(r["green_rebate"])
            ts_room, tr_room = ys + gs, yr + gr
            r_hits = [h for h in big_hit_rows if h["room_id"] == r["room_id"]]
            rooms_summary.append(
                {
                    "room_id": r["room_id"],
                    "events_count": int(r["events_count"]),
                    "yellow_spent": ys,
                    "yellow_rebate": yr,
                    "yellow_net_stored": ys - yr,
                    "green_spent": gs,
                    "green_rebate": gr,
                    "green_rtp_percent": round((gr / gs) * 100.0, 2) if gs > 0 else 0.0,
                    "net_stored": ts_room - tr_room,
                    "rtp_percent": round((tr_room / ts_room) * 100.0, 2) if ts_room > 0 else 0.0,
                    "max_multiplier": int(r["max_multiplier"]),
                    "big_hits_100x": sum(1 for h in r_hits if int(h["effective_multiplier"]) >= 100),
                    "big_hits_500x": sum(1 for h in r_hits if int(h["effective_multiplier"]) >= 500),
                }
            )

        gifts_summary: list[dict[str, Any]] = []
        for g in gift_rows:
            sp, rb = int(g["total_spent"]), int(g["total_rebate"])
            g_hits = [h for h in big_hit_rows if int(h["goods_id"]) == int(g["goods_id"])]
            g_cds = [float(h["seconds_since_last_gift_hit"]) for h in g_hits if h["seconds_since_last_gift_hit"] is not None]
            gifts_summary.append(
                {
                    "goods_id": int(g["goods_id"]),
                    "goods_name": g["goods_name"],
                    "gift_color": g["gift_color"],
                    "events_count": int(g["events_count"]),
                    "total_draws": int(g["total_draws"]),
                    "total_spent": sp,
                    "total_rebate": rb,
                    "net_stored": sp - rb,
                    "rtp_percent": round((rb / sp) * 100.0, 2) if sp > 0 else 0.0,
                    "max_multiplier": int(g["max_multiplier"]),
                    "big_hits_count": len(g_hits),
                    "avg_cooldown_s": round(sum(g_cds) / len(g_cds), 1) if g_cds else None,
                }
            )

        recent_big_hits = [dict(h) for h in big_hit_rows[:25]]

        return {
            "overview": {
                "total_events": int(overview_row["total_events"]) if overview_row else 0,
                "yellow_spent": yellow_spent,
                "yellow_rebate": yellow_rebate,
                "yellow_net_stored": yellow_spent - yellow_rebate,
                "green_spent": green_spent,
                "green_rebate": green_rebate,
                "green_rtp_percent": round((green_rebate / green_spent) * 100.0, 2) if green_spent > 0 else 0.0,
                "total_spent": total_spent,
                "total_rebate": total_rebate,
                "net_stored": total_spent - total_rebate,
                "rtp_percent": round((total_rebate / total_spent) * 100.0, 2) if total_spent > 0 else 0.0,
                "max_multiplier": int(overview_row["max_multiplier"]) if overview_row else 0,
                "total_big_hits": len(big_hit_rows),
            },
            "tiers": {
                "100x_plus": _summarize_tier(big_hit_rows, 100),
                "500x_plus": _summarize_tier(big_hit_rows, 500),
                "1000x_plus": _summarize_tier(big_hit_rows, 1000),
            },
            "rooms": rooms_summary,
            "gifts": gifts_summary,
            "recent_big_hits": recent_big_hits,
        }

    def export_big_hits_csv(self, output_path: str) -> int:
        """تصدير جدول الضربات الكبرى إلى ملف CSV للتحليل الخارجي. يعيد عدد الصفوف."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM big_hit_snapshots ORDER BY ts ASC"
            ).fetchall()

        parent = os.path.dirname(os.path.abspath(output_path))
        if parent:
            os.makedirs(parent, exist_ok=True)

        fieldnames = [
            "id", "ts", "room_id", "sender_user_id", "sender_nickname",
            "goods_id", "goods_name", "gift_color", "goods_num", "receiver_count",
            "total_price", "total_rebate", "effective_multiplier",
            "room_net_stored_before", "room_yellow_stored_before",
            "room_since_last_hit_stored", "room_yellow_since_last_hit_stored",
            "global_net_stored_before", "global_since_last_hit_stored",
            "seconds_since_last_room_hit", "seconds_since_last_gift_hit",
        ]
        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow(dict(r))
        return len(rows)


class LuckyPoolTelemetryTracker:
    """
    المتتبع اللحظي لحالة تخزين هدايا الحظ لكل غرفة وللمنصة ككل.
    يُربط مباشرة بعميل السوكت NikoSocketClient دون إرسال أي طلبات كتابة أو هدايا.
    """

    def __init__(
        self,
        store: Optional[LuckyTelemetryStore] = None,
        *,
        big_hit_multiplier: int = 100,
        big_hit_rebate: int = 50_000,
        hot_room_yellow_threshold: int = 50_000,
        on_big_hit: Optional[Callable[[BigHitSnapshot], None]] = None,
        on_hot_room: Optional[Callable[[RoomPoolState], None]] = None,
        on_lucky_gift: Optional[Callable[[LuckyGiftEvent, RoomPoolState], None]] = None,
    ) -> None:
        self.store = store
        self.big_hit_multiplier = max(1, int(big_hit_multiplier))
        self.big_hit_rebate = max(1, int(big_hit_rebate))
        self.hot_room_yellow_threshold = max(1, int(hot_room_yellow_threshold))
        self.on_big_hit = on_big_hit
        self.on_hot_room = on_hot_room
        self.on_lucky_gift = on_lucky_gift

        self.rooms: dict[str, RoomPoolState] = {}
        self.global_state: RoomPoolState = RoomPoolState(room_id="__GLOBAL__", room_title="GLOBAL")
        self._last_gift_big_hit_ts: dict[tuple[str, int], float] = {}
        self.normal_gifts_ignored: int = 0
        self.combo_events_count: int = 0
        self.combo_total_bonus: int = 0
        self.recent_combos: deque[ComboRewardEvent] = deque(maxlen=200)
        self.combo_by_gift: dict[str, dict[str, int]] = {}

    def register_room_title(self, room_id: str, title: str) -> None:
        """تحديث اسم الغرفة للعرض في الجداول."""
        state = self._get_or_create_room(room_id)
        if title:
            state.room_title = title

    def set_pre_entry_baseline(
        self,
        room_id: str,
        *,
        lucky_exp: int = 0,
        room_score: int = 0,
        rank_reset_seconds: float = 0.0,
    ) -> None:
        """تسجيل خط الأساس التاريخي للغرفة قبل دخول المراقب."""
        state = self._get_or_create_room(room_id)
        state.pre_entry_lucky_exp = max(0, int(lucky_exp))
        state.pre_entry_room_score = max(0, int(room_score))
        state.rank_reset_seconds = max(0.0, float(rank_reset_seconds))

    def _get_or_create_room(self, room_id: str) -> RoomPoolState:
        if room_id not in self.rooms:
            self.rooms[room_id] = RoomPoolState(room_id=room_id)
        return self.rooms[room_id]

    def attach_to_client(self, client: NikoSocketClient, *, room_id: str = "") -> None:
        """ربط المتتبع بعميل سوكت للاستماع لحدثي 2400 و 2415 بشكل صامت."""

        def _on_gift(packet: SocketPacket) -> None:
            if packet.json_data and isinstance(packet.json_data, dict):
                self.process_gift_dict(packet.json_data, fallback_room_id=room_id)

        def _on_combo(packet: SocketPacket) -> None:
            if packet.json_data and isinstance(packet.json_data, dict):
                self.process_combo_dict(packet.json_data, fallback_room_id=room_id)

        client.on(EVENT_LIVE_SEND_GIFT, _on_gift)
        client.on(EVENT_REWARD_COMBO, _on_combo)

    def process_gift_dict(
        self,
        data: dict[str, Any],
        *,
        fallback_room_id: str = "",
        timestamp: Optional[float] = None,
    ) -> Optional[LuckyGiftEvent]:
        """معالجة قاموس حدث 2400 وتحديث حالة التخزين وحفظ اللقطات."""
        event = LuckyGiftEvent.from_socket_dict(
            data,
            fallback_room_id=fallback_room_id,
            timestamp=timestamp,
        )
        if not event.is_lucky_gift:
            self.normal_gifts_ignored += 1
            return None

        room = self._get_or_create_room(event.room_id)
        glob = self.global_state

        # التقاط حالة التخزين قبل احتساب هذا الحدث (مهم جداً لتحليل الضربات الكبرى)
        room_net_before = room.net_stored
        room_yellow_before = room.yellow_net_stored
        room_since_hit_before = room.net_stored_since_last_big_hit
        room_yellow_since_hit_before = room.yellow_stored_since_last_big_hit
        global_net_before = glob.net_stored
        global_since_hit_before = glob.net_stored_since_last_big_hit

        # تحديث حالة الغرفة والحوض العالمي
        for state in (room, glob):
            if state.first_event_ts == 0.0:
                state.first_event_ts = event.timestamp
            state.last_event_ts = event.timestamp

            draws = event.goods_num * event.receiver_count
            if event.is_yellow:
                state.yellow_events += 1
                state.yellow_qty += draws
                state.yellow_spent += event.total_price
                state.yellow_rebate += event.total_rebate
                state.yellow_stored_since_last_big_hit += event.net_flow
                state.yellow_spent_since_last_big_hit += event.total_price
            elif event.is_green:
                state.green_events += 1
                state.green_qty += draws
                state.green_spent += event.total_price
                state.green_rebate += event.total_rebate

            state.net_stored_since_last_big_hit += event.net_flow

            if event.effective_multiplier > state.max_multiplier:
                state.max_multiplier = event.effective_multiplier

            g_stat = state.per_gift.get(event.goods_id)
            if g_stat is None:
                g_stat = GiftStats(
                    goods_id=event.goods_id,
                    goods_name=event.goods_name,
                    gift_color=event.gift_color,
                )
                state.per_gift[event.goods_id] = g_stat
            g_stat.events_count += 1
            g_stat.total_qty += draws
            g_stat.total_spent += event.total_price
            g_stat.total_rebate += event.total_rebate
            if event.effective_multiplier > g_stat.max_multiplier:
                g_stat.max_multiplier = event.effective_multiplier

        # حفظ الحدث في قاعدة البيانات
        if self.store is not None:
            try:
                self.store.insert_gift_event(
                    event,
                    room_net_stored_before=room_net_before,
                    room_yellow_stored_before=room_yellow_before,
                    global_net_stored_before=global_net_before,
                )
            except Exception as e:
                logger.warning("LuckyTelemetry: فشل حفظ حدث هدية حظ", error=str(e))

        # فحص هل هذه ضربة كبرى (Big Hit)
        is_big_hit = (
            event.effective_multiplier >= self.big_hit_multiplier
            or event.total_rebate >= self.big_hit_rebate
        )
        if is_big_hit:
            sec_since_room = (
                round(event.timestamp - room.last_big_hit_ts, 2)
                if room.last_big_hit_ts > 0.0
                else None
            )
            gift_key = (event.room_id, event.goods_id)
            prev_gift_ts = self._last_gift_big_hit_ts.get(gift_key, 0.0)
            sec_since_gift = (
                round(event.timestamp - prev_gift_ts, 2)
                if prev_gift_ts > 0.0
                else None
            )

            snap = BigHitSnapshot(
                timestamp=event.timestamp,
                room_id=event.room_id,
                sender_user_id=event.sender_user_id,
                sender_nickname=event.sender_nickname,
                goods_id=event.goods_id,
                goods_name=event.goods_name,
                gift_color=event.gift_color,
                goods_num=event.goods_num,
                receiver_count=event.receiver_count,
                total_price=event.total_price,
                total_rebate=event.total_rebate,
                effective_multiplier=event.effective_multiplier,
                room_net_stored_before=room_net_before,
                room_yellow_stored_before=room_yellow_before,
                room_since_last_hit_stored=room_since_hit_before,
                room_yellow_since_last_hit_stored=room_yellow_since_hit_before,
                global_net_stored_before=global_net_before,
                global_since_last_hit_stored=global_since_hit_before,
                seconds_since_last_room_hit=sec_since_room,
                seconds_since_last_gift_hit=sec_since_gift,
            )

            # تحديث عدادات ما بعد الضربة الكبرى
            for state in (room, glob):
                state.big_hits_count += 1
                state.last_big_hit_ts = event.timestamp
                state.last_big_hit_multiplier = event.effective_multiplier
                state.last_big_hit_gift_name = event.goods_name
                state.net_stored_since_last_big_hit = 0
                state.yellow_stored_since_last_big_hit = 0
                state.yellow_spent_since_last_big_hit = 0
                state.hot_alert_triggered = False
                g_stat = state.per_gift.get(event.goods_id)
                if g_stat is not None:
                    g_stat.big_hits_count += 1
                    g_stat.last_big_hit_ts = event.timestamp

            self._last_gift_big_hit_ts[gift_key] = event.timestamp

            if self.store is not None:
                try:
                    self.store.insert_big_hit(snap)
                except Exception as e:
                    logger.warning("LuckyTelemetry: فشل حفظ لقطة الضربة الكبرى", error=str(e))

            logger.info(
                "LuckyTelemetry: رصد ضربة كبرى",
                room_id=snap.room_id,
                gift=snap.goods_name,
                multiplier=snap.effective_multiplier,
                rebate=snap.total_rebate,
                yellow_stored_before=snap.room_yellow_since_last_hit_stored,
            )
            if self.on_big_hit is not None:
                try:
                    self.on_big_hit(snap)
                except Exception as e:
                    logger.warning("LuckyTelemetry: خطأ في callback الضربة الكبرى", error=str(e))
        else:
            # فحص تنبيه امتلاء التخزين في الغرفة (Hot Room Alert)
            if (
                not room.hot_alert_triggered
                and room.yellow_stored_since_last_big_hit >= self.hot_room_yellow_threshold
            ):
                room.hot_alert_triggered = True
                logger.info(
                    "LuckyTelemetry: غرفة ساخنة — ارتفاع صافي تخزين الهدايا الصفراء",
                    room_id=room.room_id,
                    yellow_stored=room.yellow_stored_since_last_big_hit,
                )
                if self.on_hot_room is not None:
                    try:
                        self.on_hot_room(room)
                    except Exception as e:
                        logger.warning("LuckyTelemetry: خطأ في callback الغرفة الساخنة", error=str(e))

        if self.on_lucky_gift is not None:
            try:
                self.on_lucky_gift(event, room)
            except Exception as e:
                logger.warning("LuckyTelemetry: خطأ في callback هدية الحظ", error=str(e))

        return event

    def process_combo_dict(
        self,
        data: dict[str, Any],
        *,
        fallback_room_id: str = "",
        timestamp: Optional[float] = None,
    ) -> ComboRewardEvent:
        """معالجة قاموس حدث 2415 (إشعار فوز الكومبو)."""
        event = ComboRewardEvent.from_socket_dict(
            data,
            fallback_room_id=fallback_room_id,
            timestamp=timestamp,
        )
        self.combo_events_count += 1
        self.combo_total_bonus += event.bonus
        self.recent_combos.append(event)
        g_entry = self.combo_by_gift.get(event.gift_id)
        if g_entry is None:
            g_entry = {"count": 0, "total_bonus": 0, "max_bonus": 0, "total_qty": 0}
            self.combo_by_gift[event.gift_id] = g_entry
        g_entry["count"] += 1
        g_entry["total_bonus"] += event.bonus
        g_entry["total_qty"] += event.gift_num
        if event.bonus > g_entry["max_bonus"]:
            g_entry["max_bonus"] = event.bonus

        if self.store is not None:
            try:
                self.store.insert_combo_reward(event)
            except Exception as e:
                logger.warning("LuckyTelemetry: فشل حفظ حدث الكومبو 2415", error=str(e))
        return event

    def get_global_pulse(self, window_seconds: float = 60.0) -> dict[str, Any]:
        """حساب نبض بث السيرفر العالمي (2415) خلال نافذة زمنية (الافتراضي آخر 60 ثانية)."""
        now = time.time()
        cutoff = now - window_seconds
        recent_win = [c for c in self.recent_combos if c.timestamp >= cutoff]
        top_gifts = sorted(
            self.combo_by_gift.items(),
            key=lambda kv: (kv[1]["total_bonus"], kv[1]["count"]),
            reverse=True,
        )[:5]
        return {
            "total_count": self.combo_events_count,
            "total_bonus": self.combo_total_bonus,
            "last_window_count": len(recent_win),
            "last_window_bonus": sum(c.bonus for c in recent_win),
            "top_gifts": top_gifts,
            "latest": list(self.recent_combos)[-5:][::-1],
        }
