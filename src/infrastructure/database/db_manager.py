"""
src/infrastructure/database/db_manager.py
إدارة قاعدة بيانات SQLite WAL مع دعم الاتصالات المتزامنة والمعاملات الذرية.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from src.utils.logger import logger

# محاولة استيراد الإعدادات الخارجية (إذا كانت موجودة)
try:
    from config.settings import get as _config_get
except Exception:  # pragma: no cover - config قد لا يكون متاحاً في بعض البيئات
    _config_get = None


def _resolve_db_path() -> str:
    """تحديد مسار ملف قاعدة البيانات من الإعدادات أو متغير البيئة أو القيمة الافتراضية."""
    if _config_get is not None:
        path = _config_get("database.path", None)
        if path:
            return str(path)

    env_path = os.environ.get("NIKO_DATABASE__PATH")
    if env_path:
        return env_path

    return os.environ.get("NIKO_DB_PATH", "data/niko_clean.db")


class DatabaseManager:
    """
    حامل اتصال قاعدة بيانات SQLite بأسلوب 싱글تون.
    يفعّل وضع WAL لتحسين القراءة المتزامنة والكتابة، ويفعل foreign keys.
    """

    _instance: Optional["DatabaseManager"] = None
    _connection: Optional[sqlite3.Connection] = None
    _db_path: str = ""
    _initialized: bool = False

    def __new__(cls) -> "DatabaseManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._db_path = _resolve_db_path()
        self._ensure_parent_dir()
        self._connect()
        self._initialize_schema()
        self._initialized = True

    def _ensure_parent_dir(self) -> None:
        parent = Path(self._db_path).parent
        if str(parent) and not parent.exists():
            parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> None:
        self._connection = sqlite3.connect(
            self._db_path,
            timeout=30.0,
            isolation_level=None,  # التحكم اليدوي في المعاملات (autocommit off)
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._apply_pragmas()

    def _apply_pragmas(self) -> None:
        assert self._connection is not None
        cur = self._connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA temp_store=MEMORY")
        cur.execute("PRAGMA cache_size=-64000")  # ~64 ميجابايت ذاكرة مؤقتة
        cur.close()

    def _initialize_schema(self) -> None:
        """إنشاء الجداول الأساسية إذا لم تكن موجودة."""
        statements = [
            # جدول الحسابات
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_name       TEXT    NOT NULL UNIQUE,
                username       TEXT,
                user_id        TEXT,
                token          TEXT,
                app_id         TEXT,
                device_id      TEXT,
                nickname       TEXT,
                head_img       TEXT,
                balance_gold   INTEGER DEFAULT 0,
                balance_coins  INTEGER DEFAULT 0,
                is_active      INTEGER DEFAULT 1,
                is_banned      INTEGER DEFAULT 0,
                last_login_at  TEXT,
                display_id     TEXT,
                invite_code    TEXT,
                agency_id      TEXT,
                agency_name    TEXT,
                gender         INTEGER DEFAULT 1,
                country_code   TEXT    DEFAULT 'SA',
                signature      TEXT,
                level          INTEGER DEFAULT 1,
                phone          TEXT,
                created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at     TEXT    NOT NULL DEFAULT (datetime('now'))
            )
            """,
            # جدول الجلسات
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_name    TEXT    NOT NULL UNIQUE,
                session_data TEXT,      -- JSON نصي لبيانات الجلسة
                expires_at  TEXT,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
                -- تعمّد إزالة FOREIGN KEY: الجلسات تعمل بشكل مستقل عن جدول accounts
                -- لأن المصدر الرئيسي للحسابات هو accounts.json وليس SQLite (Phase 2+)
            )
            """,
            # جدول الأرباح
            """
            CREATE TABLE IF NOT EXISTS earnings (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_name     TEXT    NOT NULL,
                room_id      TEXT,
                packet_id    TEXT,
                amount       INTEGER NOT NULL DEFAULT 0,
                currency     TEXT    DEFAULT 'coins',
                status       TEXT    DEFAULT 'success',  -- success, failed, pending
                claimed_at   TEXT    NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (bot_name) REFERENCES accounts(bot_name) ON DELETE CASCADE
            )
            """,
            # جدول الغرف المغلقة
            """
            CREATE TABLE IF NOT EXISTS closed_rooms (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id     TEXT    NOT NULL UNIQUE,
                reason      TEXT,
                closed_at   TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            )
            """,
            # جدول المتابعات (Followed Anchors)
            """
            CREATE TABLE IF NOT EXISTS followed_anchors (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_name       TEXT    NOT NULL,
                anchor_id      TEXT    NOT NULL,
                anchor_app_id  TEXT,
                created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (bot_name) REFERENCES accounts(bot_name) ON DELETE CASCADE,
                UNIQUE (bot_name, anchor_id)
            )
            """,
            # جدول جهات الاتصال المحلية (لا يمثل أصدقاء التطبيق على السيرفر)
            """
            CREATE TABLE IF NOT EXISTS local_contacts (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                account_uid    TEXT    NOT NULL,
                platform_uid   INTEGER,
                user_id        TEXT    NOT NULL DEFAULT '',
                app_id         TEXT    NOT NULL DEFAULT 'niko',
                local_name     TEXT    NOT NULL DEFAULT '',
                note           TEXT    NOT NULL DEFAULT '',
                app_nickname   TEXT    NOT NULL DEFAULT '',
                head_img       TEXT    NOT NULL DEFAULT '',
                created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at     TEXT    NOT NULL DEFAULT (datetime('now')),
                UNIQUE (app_id, account_uid)
            )
            """,
            # ─── جدول الرسائل الخاصة (Inbox) ─────────────────────────────────────
            # يحفظ آخر 500 رسالة لكل محادثة (bot_name + target_uid)
            # direction: 'in' = واردة من المستخدم | 'out' = صادرة من البوت
            """
            CREATE TABLE IF NOT EXISTS private_messages (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_name      TEXT    NOT NULL,
                direction     TEXT    NOT NULL CHECK (direction IN ('in', 'out')),
                target_uid    TEXT    NOT NULL,
                target_user_id TEXT,
                target_nick   TEXT    NOT NULL DEFAULT '',
                target_avatar TEXT    NOT NULL DEFAULT '',
                target_sex    INTEGER NOT NULL DEFAULT 1,
                content       TEXT    NOT NULL,
                msg_type      TEXT    NOT NULL DEFAULT 'text',
                is_read       INTEGER NOT NULL DEFAULT 0,
                created_at    REAL    NOT NULL DEFAULT (unixepoch())
            )
            """,
            # فهارس لتحسين الأداء
            "CREATE INDEX IF NOT EXISTS idx_earnings_bot_name ON earnings(bot_name)",
            "CREATE INDEX IF NOT EXISTS idx_earnings_claimed_at ON earnings(claimed_at)",
            "CREATE INDEX IF NOT EXISTS idx_sessions_bot_name ON sessions(bot_name)",
            "CREATE INDEX IF NOT EXISTS idx_accounts_active ON accounts(is_active)",
            "CREATE INDEX IF NOT EXISTS idx_followed_anchors_bot ON followed_anchors(bot_name)",
            "CREATE INDEX IF NOT EXISTS idx_local_contacts_updated ON local_contacts(updated_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_local_contacts_name ON local_contacts(local_name COLLATE NOCASE)",
            # فهارس الرسائل الخاصة
            "CREATE INDEX IF NOT EXISTS idx_pm_bot_target ON private_messages(bot_name, target_uid)",
            "CREATE INDEX IF NOT EXISTS idx_pm_created ON private_messages(created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_pm_unread ON private_messages(bot_name, is_read)",
        ]

        assert self._connection is not None
        cur = self._connection.cursor()
        for stmt in statements:
            cur.execute(stmt)

        # الترقية التلقائية لأعمدة جدول accounts للملف الشخصي والوكالة
        try:
            cur.execute("PRAGMA table_info(accounts)")
            existing_cols = {row[1] for row in cur.fetchall()}
            profile_columns = {
                "display_id": "TEXT",
                "invite_code": "TEXT",
                "agency_id": "TEXT",
                "agency_name": "TEXT",
                "gender": "INTEGER DEFAULT 1",
                "country_code": "TEXT DEFAULT 'SA'",
                "signature": "TEXT",
                "level": "INTEGER DEFAULT 1",
                "phone": "TEXT",
            }
            for col_name, col_type in profile_columns.items():
                if col_name not in existing_cols:
                    cur.execute(f"ALTER TABLE accounts ADD COLUMN {col_name} {col_type}")
        except Exception:
            pass

        # migration: target_sex in private_messages
        try:
            cur.execute("PRAGMA table_info(private_messages)")
            pm_cols = {row[1] for row in cur.fetchall()}
            if "target_sex" not in pm_cols:
                cur.execute("ALTER TABLE private_messages ADD COLUMN target_sex INTEGER NOT NULL DEFAULT 1")
                logger.info("✅ DB migration: added target_sex to private_messages")
        except Exception:
            pass

        cur.close()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """
        توفير سياق للاتصال بقاعدة البيانات مع ضمان إرجاعه وإغلاق المعاملة بشكل آمن.
        الاستخدام:
            with db_manager.connection() as conn:
                conn.execute("INSERT ...")
        """
        assert self._connection is not None
        try:
            yield self._connection
        except Exception:
            self._connection.rollback()
            raise

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """
        سياق لمعاملة ذرية: إذا حدث خطأ يتم التراجع (rollback)، وإلا يتم التثبيت (commit).
        يبدأ معاملة صريحة باستخدام BEGIN لأن isolation_level=None (التحكم اليدوي).
        """
        with self.connection() as conn:
            conn.execute("BEGIN")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self.connection() as conn:
            return conn.execute(sql, params)

    def executemany(self, sql: str, params_list: list[tuple]) -> sqlite3.Cursor:
        with self.connection() as conn:
            return conn.executemany(sql, params_list)

    def fetchone(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.fetchall()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
            self._initialized = False

    @property
    def db_path(self) -> str:
        return self._db_path

    @property
    def connection_obj(self) -> Optional[sqlite3.Connection]:
        return self._connection


# Instance عامة تُستخدم في جميع أنحاء المشروع
db_manager = DatabaseManager()
