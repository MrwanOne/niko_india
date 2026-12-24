"""
src/infrastructure/database/repositories.py
أنماط مراجعة (Repository) لعزل استعلامات قاعدة البيانات عن منطق الأعمال.
تحتوي على مراجع للحسابات، الجلسات، الأرباح، والغرف المغلقة.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any, Optional
from uuid import uuid4

from .db_manager import db_manager


# ════════════════════════════════════════════════════════════════════════════════
# نماذج البيانات (Data Models)
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class Account:
    bot_name: str
    username: Optional[str] = None
    user_id: Optional[str] = None
    token: Optional[str] = None
    app_id: Optional[str] = None
    device_id: Optional[str] = None
    nickname: Optional[str] = None
    head_img: Optional[str] = None
    balance_gold: int = 0
    balance_coins: int = 0
    is_active: bool = True
    is_banned: bool = False
    last_login_at: Optional[str] = None
    display_id: Optional[str] = None
    invite_code: Optional[str] = None
    agency_id: Optional[str] = None
    agency_name: Optional[str] = None
    gender: int = 1
    country_code: str = "SA"
    signature: Optional[str] = None
    level: int = 1
    phone: Optional[str] = None
    id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "bot_name": self.bot_name,
            "username": self.username,
            "user_id": self.user_id,
            "token": self.token,
            "app_id": self.app_id,
            "device_id": self.device_id,
            "nickname": self.nickname,
            "head_img": self.head_img,
            "balance_gold": self.balance_gold,
            "balance_coins": self.balance_coins,
            "is_active": int(self.is_active),
            "is_banned": int(self.is_banned),
            "last_login_at": self.last_login_at,
            "display_id": self.display_id,
            "invite_code": self.invite_code,
            "agency_id": self.agency_id,
            "agency_name": self.agency_name,
            "gender": self.gender,
            "country_code": self.country_code,
            "signature": self.signature,
            "level": self.level,
            "phone": self.phone,
        }


@dataclass
class Session:
    bot_name: str
    session_data: str  # JSON نصي
    expires_at: Optional[str] = None
    id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "bot_name": self.bot_name,
            "session_data": self.session_data,
            "expires_at": self.expires_at,
        }


@dataclass
class Earning:
    bot_name: str
    amount: int
    currency: str = "coins"
    status: str = "success"
    room_id: Optional[str] = None
    packet_id: Optional[str] = None
    claimed_at: Optional[str] = None
    id: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "bot_name": self.bot_name,
            "room_id": self.room_id,
            "packet_id": self.packet_id,
            "amount": self.amount,
            "currency": self.currency,
            "status": self.status,
            "claimed_at": self.claimed_at or datetime.now(timezone.utc).isoformat(),
        }


@dataclass
class ClosedRoom:
    room_id: str
    reason: Optional[str] = None
    id: Optional[int] = None
    closed_at: Optional[str] = None
    updated_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_id": self.room_id,
            "reason": self.reason,
        }


@dataclass
class FollowedAnchor:
    bot_name: str
    anchor_id: str
    anchor_app_id: Optional[str] = None
    created_at: Optional[str] = None
    id: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "bot_name": self.bot_name,
            "anchor_id": self.anchor_id,
            "anchor_app_id": self.anchor_app_id,
        }


@dataclass
class LocalContact:
    """جهة اتصال محلية مشتركة بين حسابات اللوحة."""

    account_uid: str
    app_id: str = "niko"
    platform_uid: Optional[int] = None
    user_id: str = ""
    local_name: str = ""
    note: str = ""
    app_nickname: str = ""
    head_img: str = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    id: Optional[int] = None

    @property
    def display_name(self) -> str:
        """الاسم الأول الذي يعرض في لوحة التحكم."""
        return self.local_name or self.app_nickname or self.account_uid

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "account_uid": self.account_uid,
            "platform_uid": self.platform_uid,
            "user_id": self.user_id,
            "app_id": self.app_id,
            "local_name": self.local_name,
            "note": self.note,
            "app_nickname": self.app_nickname,
            "head_img": self.head_img,
            "display_name": self.display_name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


# ════════════════════════════════════════════════════════════════════════════════
# مستودع أساسي (Base Repository)
# ═══════════════════════════════════════════════════════════════════════════════


class BaseRepository:
    """فئة أساسية للمراجع توفر عمليات CRUD مشتركة."""

    table: str = ""

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _row_to_dict(self, row) -> dict[str, Any]:
        if row is None:
            return {}
        return {key: row[key] for key in row.keys()}


# ════════════════════════════════════════════════════════════════════════════════
# مستودع الحسابات (Account Repository)
# ═══════════════════════════════════════════════════════════════════════════════


class AccountRepository(BaseRepository):
    table = "accounts"

    def create(self, account: Account) -> int:
        sql = f"""
            INSERT INTO {self.table}
            (bot_name, username, user_id, token, app_id, device_id,
             nickname, head_img, balance_gold, balance_coins,
             is_active, is_banned, last_login_at,
             display_id, invite_code, agency_id, agency_name,
             gender, country_code, signature, level, phone)
            VALUES (:bot_name, :username, :user_id, :token, :app_id, :device_id,
                    :nickname, :head_img, :balance_gold, :balance_coins,
                    :is_active, :is_banned, :last_login_at,
                    :display_id, :invite_code, :agency_id, :agency_name,
                    :gender, :country_code, :signature, :level, :phone)
        """
        params = account.to_dict()
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)

    def get_by_bot_name(self, bot_name: str) -> Optional[Account]:
        sql = f"SELECT * FROM {self.table} WHERE bot_name = ?"
        row = db_manager.fetchone(sql, (bot_name,))
        if row is None:
            return None
        return Account(**dict(row))

    def get_all(self, active_only: bool = True) -> list[Account]:
        sql = f"SELECT * FROM {self.table}"
        params: tuple = ()
        if active_only:
            sql += " WHERE is_active = 1"
        rows = db_manager.fetchall(sql, params)
        return [Account(**dict(r)) for r in rows]

    def update(self, bot_name: str, updates: dict[str, Any]) -> bool:
        if not updates:
            return False
        updates["updated_at"] = self._now()
        set_clause = ", ".join(f"{k} = :{k}" for k in updates)
        updates["bot_name"] = bot_name
        sql = f"UPDATE {self.table} SET {set_clause} WHERE bot_name = :bot_name"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, updates)
            return cur.rowcount > 0

    def delete(self, bot_name: str) -> bool:
        sql = f"DELETE FROM {self.table} WHERE bot_name = ?"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (bot_name,))
            return cur.rowcount > 0

    def mark_banned(self, bot_name: str) -> bool:
        return self.update(bot_name, {"is_banned": 1, "is_active": 0})

    def update_balance(self, bot_name: str, gold: int = 0, coins: int = 0) -> bool:
        return self.update(bot_name, {
            "balance_gold": gold,
            "balance_coins": coins,
        })

    def update_last_login(self, bot_name: str) -> bool:
        return self.update(bot_name, {"last_login_at": self._now()})


# ════════════════════════════════════════════════════════════════════════════════
# مستودع الجلسات (Session Repository)
# ═══════════════════════════════════════════════════════════════════════════════


class SessionRepository(BaseRepository):
    table = "sessions"

    def create(self, session: Session) -> int:
        sql = f"""
            INSERT INTO {self.table} (bot_name, session_data, expires_at)
            VALUES (:bot_name, :session_data, :expires_at)
        """
        params = session.to_dict()
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)

    def get_by_bot_name(self, bot_name: str) -> Optional[Session]:
        sql = f"SELECT * FROM {self.table} WHERE bot_name = ?"
        row = db_manager.fetchone(sql, (bot_name,))
        if row is None:
            return None
        return Session(**dict(row))

    def upsert(self, session: Session) -> int:
        """إدراج أو تحديث الجلسة للبوت المحدد."""
        existing = self.get_by_bot_name(session.bot_name)
        if existing:
            sql = f"""
                UPDATE {self.table}
                SET session_data = :session_data, expires_at = :expires_at,
                    updated_at = :updated_at
                WHERE bot_name = :bot_name
            """
            params = session.to_dict()
            params["updated_at"] = self._now()
            with db_manager.transaction() as conn:
                conn.execute(sql, params)
            return existing.id or 0
        return self.create(session)

    def delete(self, bot_name: str) -> bool:
        sql = f"DELETE FROM {self.table} WHERE bot_name = ?"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (bot_name,))
            return cur.rowcount > 0


# ════════════════════════════════════════════════════════════════════════════════
# مستودع الأرباح (Earnings Repository)
# ═══════════════════════════════════════════════════════════════════════════════


class EarningsRepository(BaseRepository):
    table = "earnings"

    def create(self, earning: Earning) -> int:
        sql = f"""
            INSERT INTO {self.table}
            (bot_name, room_id, packet_id, amount, currency, status, claimed_at)
            VALUES (:bot_name, :room_id, :packet_id, :amount, :currency, :status, :claimed_at)
        """
        params = earning.to_dict()
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)

    def get_by_bot_name(
        self,
        bot_name: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Earning]:
        sql = f"""
            SELECT * FROM {self.table}
            WHERE bot_name = ?
            ORDER BY claimed_at DESC
            LIMIT ? OFFSET ?
        """
        rows = db_manager.fetchall(sql, (bot_name, limit, offset))
        return [Earning(**dict(r)) for r in rows]

    def get_total_by_bot_name(self, bot_name: str, currency: str = "coins") -> int:
        sql = f"""
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM {self.table}
            WHERE bot_name = ? AND currency = ? AND status = 'success'
        """
        row = db_manager.fetchone(sql, (bot_name, currency))
        return int(row["total"]) if row else 0

    def get_all_totals(self) -> list[dict[str, Any]]:
        sql = f"""
            SELECT bot_name, currency,
                   COALESCE(SUM(amount), 0) AS total,
                   COUNT(*) AS count
            FROM {self.table}
            WHERE status = 'success'
            GROUP BY bot_name, currency
            ORDER BY total DESC
        """
        rows = db_manager.fetchall(sql)
        return [dict(r) for r in rows]

    def delete_old(self, days: int = 90) -> int:
        sql = f"""
            DELETE FROM {self.table}
            WHERE claimed_at < datetime('now', '-{days} days')
        """
        with db_manager.transaction() as conn:
            cur = conn.execute(sql)
            return cur.rowcount


# ════════════════════════════════════════════════════════════════════════════════
# مستودع الغرف المغلقة (Closed Room Repository)
# ═══════════════════════════════════════════════════════════════════════════════


class ClosedRoomRepository(BaseRepository):
    table = "closed_rooms"

    def create(self, room: ClosedRoom) -> int:
        sql = f"""
            INSERT INTO {self.table} (room_id, reason)
            VALUES (:room_id, :reason)
        """
        params = room.to_dict()
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, params)
            return int(cur.lastrowid)

    def get_by_room_id(self, room_id: str) -> Optional[ClosedRoom]:
        sql = f"SELECT * FROM {self.table} WHERE room_id = ?"
        row = db_manager.fetchone(sql, (room_id,))
        if row is None:
            return None
        return ClosedRoom(**dict(row))

    def exists(self, room_id: str) -> bool:
        row = db_manager.fetchone(
            f"SELECT 1 FROM {self.table} WHERE room_id = ?",
            (room_id,),
        )
        return row is not None

    def add(self, room_id: str, reason: Optional[str] = None) -> int:
        """إضافة غرفة إلى قائمة الغرف المغلقة (أو تحديثها إذا كانت موجودة)."""
        if self.exists(room_id):
            sql = f"""
                UPDATE {self.table}
                SET reason = :reason, updated_at = :updated_at
                WHERE room_id = :room_id
            """
            with db_manager.transaction() as conn:
                conn.execute(sql, {"room_id": room_id, "reason": reason, "updated_at": self._now()})
            row = self.get_by_room_id(room_id)
            return row.id or 0
        return self.create(ClosedRoom(room_id=room_id, reason=reason))

    def remove(self, room_id: str) -> bool:
        sql = f"DELETE FROM {self.table} WHERE room_id = ?"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (room_id,))
            return cur.rowcount > 0

    def get_all(self) -> list[ClosedRoom]:
        sql = f"SELECT * FROM {self.table} ORDER BY closed_at DESC"
        rows = db_manager.fetchall(sql)
        return [ClosedRoom(**dict(r)) for r in rows]


class FollowedAnchorRepository(BaseRepository):
    """مرجع المتابعات (المذيعين المتابعين بواسطة البوتات)."""

    def __init__(self) -> None:
        self.table = "followed_anchors"

    def create(self, anchor: FollowedAnchor) -> int:
        data = anchor.to_dict()
        data["created_at"] = anchor.created_at or self._now()
        sql = f"""
            INSERT INTO {self.table} (bot_name, anchor_id, anchor_app_id, created_at)
            VALUES (:bot_name, :anchor_id, :anchor_app_id, :created_at)
        """
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, data)
            return cur.lastrowid or 0

    def exists(self, bot_name: str, anchor_id: str) -> bool:
        sql = f"SELECT 1 FROM {self.table} WHERE bot_name = ? AND anchor_id = ?"
        return db_manager.fetchone(sql, (bot_name, anchor_id)) is not None

    def get_by_bot(self, bot_name: str) -> list[FollowedAnchor]:
        sql = f"SELECT * FROM {self.table} WHERE bot_name = ? ORDER BY created_at DESC"
        rows = db_manager.fetchall(sql, (bot_name,))
        return [FollowedAnchor(**dict(r)) for r in rows]

    def remove(self, bot_name: str, anchor_id: str) -> bool:
        sql = f"DELETE FROM {self.table} WHERE bot_name = ? AND anchor_id = ?"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (bot_name, anchor_id))
            return cur.rowcount > 0


class LocalContactRepository(BaseRepository):
    """مستودع جهات الاتصال المحلية المشتركة بين البوتات."""

    _editable_fields = {
        "platform_uid",
        "user_id",
        "app_id",
        "local_name",
        "note",
        "app_nickname",
        "head_img",
    }

    def __init__(self) -> None:
        self.table = "local_contacts"

    def create(self, contact: LocalContact) -> int:
        """إضافة جهة اتصال جديدة مع منع تكرار رقم الحساب في التطبيق نفسه."""
        now = self._now()
        data = contact.to_dict()
        data["app_id"] = str(data.get("app_id") or "niko")
        data["created_at"] = contact.created_at or now
        data["updated_at"] = contact.updated_at or now
        sql = f"""
            INSERT INTO {self.table}
                (account_uid, platform_uid, user_id, app_id, local_name, note,
                 app_nickname, head_img, created_at, updated_at)
            VALUES
                (:account_uid, :platform_uid, :user_id, :app_id, :local_name, :note,
                 :app_nickname, :head_img, :created_at, :updated_at)
        """
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, data)
            return int(cur.lastrowid or 0)

    def get_by_id(self, contact_id: int) -> Optional[LocalContact]:
        row = db_manager.fetchone(
            f"SELECT * FROM {self.table} WHERE id = ?",
            (contact_id,),
        )
        return LocalContact(**dict(row)) if row is not None else None

    def get_by_account_uid(
        self,
        account_uid: str,
        app_id: str = "niko",
    ) -> Optional[LocalContact]:
        row = db_manager.fetchone(
            f"SELECT * FROM {self.table} WHERE app_id = ? AND account_uid = ?",
            (app_id, account_uid),
        )
        return LocalContact(**dict(row)) if row is not None else None

    def list_all(self, search: str = "") -> list[LocalContact]:
        """جلب جهات الاتصال، مع بحث محلي في الاسم والرقم والملاحظات."""
        sql = f"""
            SELECT * FROM {self.table}
            WHERE instr(lower(account_uid), lower(?)) > 0
               OR instr(lower(local_name), lower(?)) > 0
               OR instr(lower(app_nickname), lower(?)) > 0
               OR instr(lower(note), lower(?)) > 0
            ORDER BY
                COALESCE(NULLIF(local_name, ''), NULLIF(app_nickname, ''), account_uid) COLLATE NOCASE ASC,
                created_at DESC
        """
        normalized_search = search.strip()
        rows = db_manager.fetchall(
            sql,
            (normalized_search, normalized_search, normalized_search, normalized_search),
        )
        return [LocalContact(**dict(row)) for row in rows]

    def update(self, contact_id: int, updates: dict[str, Any]) -> bool:
        """تحديث الحقول المسموح بها فقط، مع تحديث وقت آخر تعديل."""
        clean_updates = {
            key: value for key, value in updates.items() if key in self._editable_fields
        }
        if not clean_updates:
            return False

        clean_updates["updated_at"] = self._now()
        set_clause = ", ".join(f"{key} = :{key}" for key in clean_updates)
        clean_updates["id"] = contact_id
        sql = f"UPDATE {self.table} SET {set_clause} WHERE id = :id"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, clean_updates)
            return cur.rowcount > 0

    def delete(self, contact_id: int) -> bool:
        """حذف جهة اتصال المحلية."""
        sql = f"DELETE FROM {self.table} WHERE id = ?"
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (contact_id,))
            return cur.rowcount > 0


# ════════════════════════════════════════════════════════════════════════════════
# مثيلات جاهزة للاستخدام مباشرة
# ═══════════════════════════════════════════════════════════════════════════════

account_repo = AccountRepository()
session_repo = SessionRepository()
earnings_repo = EarningsRepository()
closed_room_repo = ClosedRoomRepository()
followed_anchor_repo = FollowedAnchorRepository()
local_contact_repo = LocalContactRepository()


# ════════════════════════════════════════════════════════════════════════════════
# نموذج وخزان الرسائل الخاصة (Private Messages / Inbox)
# ═══════════════════════════════════════════════════════════════════════════════

MAX_MESSAGES_PER_CONVERSATION = 500  # الحد الأقصى للرسائل المحفوظة لكل محادثة


@dataclass
class PrivateMessage:
    """رسالة خاصة بين بوت وحساب مستخدم."""

    bot_name: str
    direction: str          # 'in' | 'out'
    target_uid: str         # الـ displayId أو UID للمستخدم الآخر
    content: str
    target_user_id: Optional[str] = None   # userId الداخلي (مختلف عن displayId)
    target_nick: str = ""
    target_avatar: str = ""
    target_sex: int = 1   # جنس المستخدم الآخر: 1=ذكر، 0=أنثى
    msg_type: str = "text"  # 'text' | 'gift'
    is_read: bool = False
    created_at: Optional[float] = None
    id: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "bot_name": self.bot_name,
            "direction": self.direction,
            "target_uid": self.target_uid,
            "target_user_id": self.target_user_id,
            "target_nick": self.target_nick,
            "target_avatar": self.target_avatar,
            "target_sex": self.target_sex,
            "content": self.content,
            "msg_type": self.msg_type,
            "is_read": self.is_read,
            "created_at": self.created_at,
        }


class PrivateMessageRepository(BaseRepository):
    """خزان الرسائل الخاصة — يحفظ آخر MAX_MESSAGES_PER_CONVERSATION لكل محادثة."""

    table = "private_messages"

    # ── كتابة ──────────────────────────────────────────────────────────────────

    def save(self, msg: PrivateMessage) -> int:
        """حفظ رسالة جديدة وإرجاع id الرسالة المُدرجة. يُطبق الحد التلقائياً."""
        created_at = msg.created_at if msg.created_at is not None else time.time()
        sql = """
            INSERT INTO private_messages
                (bot_name, direction, target_uid, target_user_id,
                 target_nick, target_avatar, target_sex, content, msg_type, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (
                msg.bot_name,
                msg.direction,
                msg.target_uid,
                msg.target_user_id,
                msg.target_nick,
                msg.target_avatar,
                msg.target_sex,
                msg.content,
                msg.msg_type,
                int(msg.is_read),
                created_at,
            ))
            new_id = cur.lastrowid

            # ── تطبيق الحد الأقصى: احذف القديمة إذا تجاوز العدد ──
            count_sql = """
                SELECT COUNT(*) FROM private_messages
                WHERE bot_name = ? AND target_uid = ?
            """
            count = conn.execute(count_sql, (msg.bot_name, msg.target_uid)).fetchone()[0]
            if count > MAX_MESSAGES_PER_CONVERSATION:
                excess = count - MAX_MESSAGES_PER_CONVERSATION
                delete_sql = """
                    DELETE FROM private_messages
                    WHERE id IN (
                        SELECT id FROM private_messages
                        WHERE bot_name = ? AND target_uid = ?
                        ORDER BY created_at ASC, id ASC
                        LIMIT ?
                    )
                """
                conn.execute(delete_sql, (msg.bot_name, msg.target_uid, excess))

        return new_id  # type: ignore[return-value]

    def mark_read(self, bot_name: str, target_uid: str) -> int:
        """تعليم جميع رسائل محادثة كمقروءة، يُرجع عدد الصفوف المحدثة."""
        sql = """
            UPDATE private_messages SET is_read = 1
            WHERE bot_name = ? AND target_uid = ? AND is_read = 0
        """
        with db_manager.transaction() as conn:
            cur = conn.execute(sql, (bot_name, target_uid))
            return cur.rowcount

    # ── قراءة ──────────────────────────────────────────────────────────────────

    def get_messages(
        self,
        bot_name: str,
        target_uid: str,
        limit: int = 100,
        before_id: Optional[int] = None,
    ) -> list[PrivateMessage]:
        """
        جلب رسائل محادثة واحدة مرتبة من الأقدم للأحدث.
        يدعم pagination عبر before_id لتحميل الرسائل الأقدم.
        """
        if before_id:
            sql = """
                SELECT * FROM private_messages
                WHERE bot_name = ? AND target_uid = ? AND id < ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
            """
            rows = db_manager.fetchall(sql, (bot_name, target_uid, before_id, limit))
        else:
            sql = """
                SELECT * FROM private_messages
                WHERE bot_name = ? AND target_uid = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
            """
            rows = db_manager.fetchall(sql, (bot_name, target_uid, limit))

        return [self._row_to_msg(r) for r in reversed(rows)]

    def get_conversations(self, bot_name: str) -> list[dict[str, Any]]:
        """
        جلب قائمة المحادثات لبوت معين.
        كل محادثة = target_uid واحد مع:
        - آخر رسالة
        - عدد غير المقروء
        - بيانات المستخدم الآخر (nick, avatar)
        """
        sql = """
            SELECT
                target_uid,
                MAX(target_nick)        AS target_nick,
                MAX(target_avatar)      AS target_avatar,
                MAX(target_user_id)     AS target_user_id,
                MAX(target_sex)         AS target_sex,
                COUNT(*)                AS total_msgs,
                SUM(CASE WHEN is_read = 0 AND direction = 'in' THEN 1 ELSE 0 END)
                                        AS unread_count,
                MAX(created_at)         AS last_at,
                (
                    SELECT content FROM private_messages pm2
                    WHERE pm2.bot_name = pm.bot_name
                      AND pm2.target_uid = pm.target_uid
                    ORDER BY pm2.created_at DESC, pm2.id DESC LIMIT 1
                )                       AS last_content,
                (
                    SELECT direction FROM private_messages pm3
                    WHERE pm3.bot_name = pm.bot_name
                      AND pm3.target_uid = pm.target_uid
                    ORDER BY pm3.created_at DESC, pm3.id DESC LIMIT 1
                )                       AS last_direction
            FROM private_messages pm
            WHERE bot_name = ?
            GROUP BY target_uid
            ORDER BY last_at DESC
        """
        rows = db_manager.fetchall(sql, (bot_name,))
        return [dict(r) for r in rows]

    def get_all_conversations(self) -> list[dict[str, Any]]:
        """جلب قائمة كل المحادثات لجميع البوتات مجمعة."""
        sql = """
            SELECT
                bot_name,
                target_uid,
                MAX(target_nick)    AS target_nick,
                MAX(target_avatar)  AS target_avatar,
                MAX(target_sex)     AS target_sex,
                SUM(CASE WHEN is_read = 0 AND direction = 'in' THEN 1 ELSE 0 END)
                                    AS unread_count,
                MAX(created_at)     AS last_at,
                (
                    SELECT content FROM private_messages pm2
                    WHERE pm2.bot_name = pm.bot_name
                      AND pm2.target_uid = pm.target_uid
                    ORDER BY pm2.created_at DESC, pm2.id DESC LIMIT 1
                )                   AS last_content,
                (
                    SELECT direction FROM private_messages pm3
                    WHERE pm3.bot_name = pm.bot_name
                      AND pm3.target_uid = pm.target_uid
                    ORDER BY pm3.created_at DESC, pm3.id DESC LIMIT 1
                )                   AS last_direction
            FROM private_messages pm
            GROUP BY bot_name, target_uid
            ORDER BY last_at DESC
        """
        rows = db_manager.fetchall(sql, ())
        return [dict(r) for r in rows]

    def get_unread_count(self, bot_name: Optional[str] = None) -> int:
        """إجمالي الرسائل الواردة غير المقروءة (لبوت محدد أو لجميع البوتات)."""
        if bot_name:
            sql = "SELECT COUNT(*) FROM private_messages WHERE bot_name = ? AND is_read = 0 AND direction = 'in'"
            row = db_manager.fetchone(sql, (bot_name,))
        else:
            sql = "SELECT COUNT(*) FROM private_messages WHERE is_read = 0 AND direction = 'in'"
            row = db_manager.fetchone(sql, ())
        return row[0] if row else 0

    # ── مساعد ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_msg(row: Any) -> PrivateMessage:
        d = dict(row)
        return PrivateMessage(
            id=d.get("id"),
            bot_name=d["bot_name"],
            direction=d["direction"],
            target_uid=d["target_uid"],
            target_user_id=d.get("target_user_id"),
            target_nick=d.get("target_nick") or "",
            target_avatar=d.get("target_avatar") or "",
            target_sex=int(d.get("target_sex", 1)),
            content=d["content"],
            msg_type=d.get("msg_type") or "text",
            is_read=bool(d.get("is_read")),
            created_at=d.get("created_at"),
        )


private_message_repo = PrivateMessageRepository()

__all__ = [
    "Account",
    "Session",
    "Earning",
    "ClosedRoom",
    "FollowedAnchor",
    "LocalContact",
    "PrivateMessage",
    "BaseRepository",
    "AccountRepository",
    "SessionRepository",
    "EarningsRepository",
    "ClosedRoomRepository",
    "FollowedAnchorRepository",
    "LocalContactRepository",
    "PrivateMessageRepository",
    "account_repo",
    "session_repo",
    "earnings_repo",
    "closed_room_repo",
    "followed_anchor_repo",
    "local_contact_repo",
    "private_message_repo",
    "MAX_MESSAGES_PER_CONVERSATION",
]
