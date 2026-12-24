#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/migrate_json_to_sqlite.py
نقل البيانات من ملفات JSON إلى قاعدة بيانات SQLite.

يدعم نقل:
  - accounts.json  -> جدول accounts
  - sessions/*.json -> جدول sessions
  - closed_chat_rooms.json -> جدول closed_rooms
  - followed_anchors.json -> جدول followed_anchors

الاستخدام:
    python3 scripts/migrate_json_to_sqlite.py          # نقل فعلي
    python3 scripts/migrate_json_to_sqlite.py --dry-run # تجربة دون تعديل
    python3 scripts/migrate_json_to_sqlite.py --backup   # نسخ احتياطي قبل النقل
    python3 scripts/migrate_json_to_sqlite.py --verify   # التحقق بعد النقل
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# تأكد من أن الجذر في المسار للاستيراد
_HERE = Path(__file__).resolve().parent
_PROJECT_ROOT = _HERE.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.infrastructure.database.db_manager import db_manager  # noqa: E402
from src.infrastructure.database.repositories import (  # noqa: E402
    Account,
    Earning,
    FollowedAnchor,
    Session,
    account_repo,
    closed_room_repo,
    earnings_repo,
    followed_anchor_repo,
    session_repo,
)

# ════════════════════════════════════════════════════════════════════════════════
# مسارات الملفات الافتراضية
# ════════════════════════════════════════════════════════════════════════════════

DEFAULT_ACCOUNTS_FILE = _PROJECT_ROOT / "accounts.json"
DEFAULT_SESSIONS_DIR = _PROJECT_ROOT / "sessions"
DEFAULT_CLOSED_ROOMS_FILE = _PROJECT_ROOT / "closed_chat_rooms.json"
DEFAULT_FOLLOWED_ANCHORS_FILE = _PROJECT_ROOT / "followed_anchors.json"
DEFAULT_BACKUP_DIR = _PROJECT_ROOT / "backup_json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _backup_file(src: Path, backup_dir: Path) -> None:
    """إنشاء نسخة احتياطية من ملف واحد."""
    if not src.exists():
        return
    backup_dir.mkdir(parents=True, exist_ok=True)
    dst = backup_dir / src.name
    if dst.exists():
        # إضافة طابع زمني لتجنب الكتابة فوق نسخة موجودة
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dst = backup_dir / f"{src.stem}_{stamp}{src.suffix}"
    shutil.copy2(src, dst)
    print(f"  📦 نسخة احتياطية: {src.name} -> {dst}")


def _backup_sessions(sessions_dir: Path, backup_dir: Path) -> None:
    """نسخ احتياطي لكل ملفات الجلسات."""
    if not sessions_dir.exists():
        return
    backup_dir.mkdir(parents=True, exist_ok=True)
    for f in sessions_dir.glob("*.json"):
        if f.name == ".gitkeep":
            continue
        dst = backup_dir / f.name
        if dst.exists():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dst = backup_dir / f"{f.stem}_{stamp}{f.suffix}"
        shutil.copy2(f, dst)
        print(f"  📦 نسخة احتياطية: sessions/{f.name} -> {dst}")


# ════════════════════════════════════════════════════════════════════════════════
# دوال النقل لكل نوع بيانات
# ════════════════════════════════════════════════════════════════════════════════


def migrate_accounts(accounts_file: Path, dry_run: bool = False) -> dict[str, int]:
    """نقل الحسابات من accounts.json إلى جدول accounts."""
    stats = {"read": 0, "inserted": 0, "skipped": 0, "errors": 0}

    if not accounts_file.exists():
        print(f"  ⚠️  ملف غير موجود: {accounts_file}")
        return stats

    with open(accounts_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    accounts = data.get("accounts", {})
    stats["read"] = len(accounts)

    for bot_name, acc_data in accounts.items():
        try:
            credentials = acc_data.get("credentials", {})
            profile = acc_data.get("profile", {})
            device = acc_data.get("device", {})
            session_info = acc_data.get("session", {})

            account = Account(
                bot_name=bot_name,
                username=acc_data.get("label"),
                user_id=str(credentials.get("user_id", "")),
                token=credentials.get("token"),
                app_id=credentials.get("app_id"),
                device_id=device.get("device_id"),
                nickname=profile.get("nickname"),
                head_img=profile.get("head_img"),
                balance_gold=0,
                balance_coins=0,
                is_active=bool(acc_data.get("enabled", True)),
                is_banned=False,
                last_login_at=session_info.get("last_login"),
            )

            if dry_run:
                stats["inserted"] += 1
                print(f"  [DRY-RUN] سيُضاف حساب: {bot_name}")
            else:
                existing = account_repo.get_by_bot_name(bot_name)
                if existing:
                    stats["skipped"] += 1
                    print(f"  ⏭️  موجود مسبقاً (تجاوز): {bot_name}")
                else:
                    account_repo.create(account)
                    stats["inserted"] += 1
                    print(f"  ✅ أُضيف حساب: {bot_name}")

        except Exception as e:
            stats["errors"] += 1
            print(f"  ❌ خطأ في حساب {bot_name}: {e}")

    return stats


def migrate_sessions(sessions_dir: Path, dry_run: bool = False) -> dict[str, int]:
    """نقل جلسات البوتات من مجلد sessions/ إلى جدول sessions."""
    stats = {"read": 0, "inserted": 0, "skipped": 0, "errors": 0}

    if not sessions_dir.exists():
        print(f"  ⚠️  مجلد غير موجود: {sessions_dir}")
        return stats

    session_files = [f for f in sessions_dir.glob("*.json") if f.name != ".gitkeep"]
    stats["read"] = len(session_files)

    for sf in session_files:
        try:
            with open(sf, "r", encoding="utf-8") as f:
                sess_data = json.load(f)

            bot_name = sess_data.get("account_name") or sf.stem.replace("session_", "")
            session_data_json = json.dumps(sess_data, ensure_ascii=False)
            expires_at = sess_data.get("session", {}).get("expires_at")

            session = Session(
                bot_name=bot_name,
                session_data=session_data_json,
                expires_at=expires_at,
            )

            if dry_run:
                stats["inserted"] += 1
                print(f"  [DRY-RUN] سيُضاف جلسة: {bot_name}")
            else:
                existing = session_repo.get_by_bot_name(bot_name)
                if existing:
                    stats["skipped"] += 1
                    print(f"  ⏭️  جلسة موجودة مسبقاً (تجاوز): {bot_name}")
                else:
                    session_repo.create(session)
                    stats["inserted"] += 1
                    print(f"  ✅ أُضيفت جلسة: {bot_name}")

        except Exception as e:
            stats["errors"] += 1
            print(f"  ❌ خطأ في جلسة {sf.name}: {e}")

    return stats


def migrate_closed_rooms(closed_rooms_file: Path, dry_run: bool = False) -> dict[str, int]:
    """نقل الغرف المغلقة من closed_chat_rooms.json إلى جدول closed_rooms."""
    stats = {"read": 0, "inserted": 0, "skipped": 0, "errors": 0}

    if not closed_rooms_file.exists():
        print(f"  ⚠️  ملف غير موجود: {closed_rooms_file}")
        return stats

    with open(closed_rooms_file, "r", encoding="utf-8") as f:
        rooms = json.load(f)

    if not isinstance(rooms, list):
        print(f"  ⚠️  تنسيق غير متوقع في {closed_rooms_file} (نتوقع قائمة)")
        return stats

    stats["read"] = len(rooms)

    for room_id in rooms:
        try:
            if dry_run:
                stats["inserted"] += 1
                print(f"  [DRY-RUN] ستُضاف غرفة مغلقة: {room_id}")
            else:
                if closed_room_repo.exists(str(room_id)):
                    stats["skipped"] += 1
                    print(f"  ⏭️  غرفة موجودة مسبقاً (تجاوز): {room_id}")
                else:
                    closed_room_repo.add(str(room_id), reason="مستورد من closed_chat_rooms.json")
                    stats["inserted"] += 1
                    print(f"  ✅ أُضيفت غرفة مغلقة: {room_id}")

        except Exception as e:
            stats["errors"] += 1
            print(f"  ❌ خطأ في الغرفة {room_id}: {e}")

    return stats


def migrate_followed_anchors(followed_anchors_file: Path, dry_run: bool = False) -> dict[str, int]:
    """نقل المتابعات من followed_anchors.json إلى جدول followed_anchors."""
    stats = {"read": 0, "inserted": 0, "skipped": 0, "errors": 0}

    if not followed_anchors_file.exists():
        print(f"  ⚠️  ملف غير موجود: {followed_anchors_file}")
        return stats

    with open(followed_anchors_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        print(f"  ⚠️  تنسيق غير متوقع في {followed_anchors_file} (نتوقع قاموس)")
        return stats

    total_anchors = sum(len(v) for v in data.values() if isinstance(v, list))
    stats["read"] = total_anchors

    for bot_name, anchors in data.items():
        if not isinstance(anchors, list):
            continue
        for anchor_entry in anchors:
            try:
                # صيغة الإدخال قد تكون: "appId:userId" أو مجرد "userId"
                if isinstance(anchor_entry, str):
                    parts = anchor_entry.split(":", 1)
                    anchor_app_id = parts[0] if len(parts) == 2 else None
                    anchor_id = parts[-1]
                elif isinstance(anchor_entry, dict):
                    anchor_id = anchor_entry.get("anchor_id") or anchor_entry.get("user_id") or str(anchor_entry)
                    anchor_app_id = anchor_entry.get("anchor_app_id") or anchor_entry.get("app_id")
                else:
                    anchor_id = str(anchor_entry)
                    anchor_app_id = None

                if dry_run:
                    stats["inserted"] += 1
                    print(f"  [DRY-RUN] سيُضاف متابعة: {bot_name} -> {anchor_id}")
                else:
                    if followed_anchor_repo.exists(bot_name, anchor_id):
                        stats["skipped"] += 1
                    else:
                        followed_anchor_repo.create(
                            FollowedAnchor(
                                bot_name=bot_name,
                                anchor_id=anchor_id,
                                anchor_app_id=anchor_app_id,
                            )
                        )
                        stats["inserted"] += 1

            except Exception as e:
                stats["errors"] += 1
                print(f"  ❌ خطأ في متابعة {bot_name} -> {anchor_entry}: {e}")

    return stats


def verify_migration() -> dict[str, int]:
    """التحقق من صحة البيانات بعد النقل."""
    results = {}

    results["accounts"] = len(account_repo.get_all(active_only=False))
    # sessions count via raw query
    import sqlite3
    conn = db_manager.connection_obj
    results["sessions"] = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    results["earnings"] = conn.execute("SELECT COUNT(*) FROM earnings").fetchone()[0]
    results["closed_rooms"] = conn.execute("SELECT COUNT(*) FROM closed_rooms").fetchone()[0]
    results["followed_anchors"] = conn.execute("SELECT COUNT(*) FROM followed_anchors").fetchone()[0]

    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="نقل البيانات من ملفات JSON إلى قاعدة بيانات SQLite"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="تجربة بدون تعديل أي بيانات (عرض فقط ما سيتم)",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        help="إنشاء نسخ احتياطية من ملفات JSON قبل النقل",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="التحقق من صحة البيانات بعد النقل",
    )
    parser.add_argument(
        "--accounts-file",
        default=str(DEFAULT_ACCOUNTS_FILE),
        help="مسار ملف accounts.json",
    )
    parser.add_argument(
        "--sessions-dir",
        default=str(DEFAULT_SESSIONS_DIR),
        help="مجلد ملفات الجلسات",
    )
    parser.add_argument(
        "--closed-rooms-file",
        default=str(DEFAULT_CLOSED_ROOMS_FILE),
        help="مسار ملف closed_chat_rooms.json",
    )
    parser.add_argument(
        "--followed-anchors-file",
        default=str(DEFAULT_FOLLOWED_ANCHORS_FILE),
        help="مسار ملف followed_anchors.json",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="مسار قاعدة بيانات SQLite (افتراضي: من الإعدادات أو متغير البيئة)",
    )

    args = parser.parse_args()

    if args.db_path:
        os.environ["NIKO_DB_PATH"] = args.db_path

    print("=" * 60)
    print("🔄 بدء نقل البيانات من JSON إلى SQLite")
    print("=" * 60)
    print(f"قاعدة البيانات: {db_manager.db_path}")
    print(f"الوضع: {'تجربة (Dry-Run)' if args.dry_run else 'نقل فعلي'}")
    print()

    # نسخ احتياطي
    if args.backup and not args.dry_run:
        print("📦 إنشاء نسخ احتياطية...")
        _backup_file(Path(args.accounts_file), DEFAULT_BACKUP_DIR)
        _backup_sessions(Path(args.sessions_dir), DEFAULT_BACKUP_DIR)
        _backup_file(Path(args.closed_rooms_file), DEFAULT_BACKUP_DIR)
        _backup_file(Path(args.followed_anchors_file), DEFAULT_BACKUP_DIR)
        print()

    total_stats = {
        "accounts": {"read": 0, "inserted": 0, "skipped": 0, "errors": 0},
        "sessions": {"read": 0, "inserted": 0, "skipped": 0, "errors": 0},
        "closed_rooms": {"read": 0, "inserted": 0, "skipped": 0, "errors": 0},
        "followed_anchors": {"read": 0, "inserted": 0, "skipped": 0, "errors": 0},
    }

    # 1. نقل الحسابات
    print("1️⃣  نقل الحسابات (accounts)...")
    total_stats["accounts"] = migrate_accounts(Path(args.accounts_file), dry_run=args.dry_run)
    print()

    # 2. نقل الجلسات
    print("2️⃣  نقل الجلسات (sessions)...")
    total_stats["sessions"] = migrate_sessions(Path(args.sessions_dir), dry_run=args.dry_run)
    print()

    # 3. نقل الغرف المغلقة
    print("3️⃣  نقل الغرف المغلقة (closed_rooms)...")
    total_stats["closed_rooms"] = migrate_closed_rooms(Path(args.closed_rooms_file), dry_run=args.dry_run)
    print()

    # 4. نقل المتابعات
    print("4️⃣  نقل المتابعات (followed_anchors)...")
    total_stats["followed_anchors"] = migrate_followed_anchors(
        Path(args.followed_anchors_file), dry_run=args.dry_run
    )
    print()

    # ملخص الإحصائيات
    print("=" * 60)
    print("📊 ملخص عملية النقل")
    print("=" * 60)
    for label, s in total_stats.items():
        print(
            f"  {label:20s} | مقروء: {s['read']:4d} | "
            f"أُضيف: {s['inserted']:4d} | تجاوز: {s['skipped']:4d} | "
            f"أخطاء: {s['errors']:4d}"
        )
    print()

    # التحقق
    if args.verify and not args.dry_run:
        print("🔍 التحقق من البيانات المنقولة...")
        v = verify_migration()
        for label, count in v.items():
            print(f"  {label:20s} : {count} سجل")
        print()

    if args.dry_run:
        print("⚠️  كانت هذه تجربة (Dry-Run) — لم يتم تعديل أي بيانات.")
        print("    شغّل السكربت بدون --dry-run للنقل الفعلي.")
    else:
        print("✅ اكتمل نقل البيانات بنجاح!")

    db_manager.close()


if __name__ == "__main__":
    main()
