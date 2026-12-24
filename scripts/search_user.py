#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
أداة الاستعلام والبحث عن مستخدمي Niko وحفظ بيانات السيرفر في ملفات JSON.
(Niko User Search & Data Exporter CLI)

الاستخدام:
    python3 scripts/search_user.py 591872835
    python3 scripts/search_user.py 591872835 594004175 --bot bot3
    python3 scripts/search_user.py --file uids.txt --output-dir data/searched_users
    python3 scripts/search_user.py (تشغيل تفاعلي بالموجه)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from niko_client import AR_APP_ID_PRO, NikoClient, load_accounts
from src.utils.logger import logger


def get_searcher_client(preferred_bot: Optional[str] = None) -> NikoClient:
    """الحصول على عميل نشط لتنفيذ عمليات البحث"""
    clients = load_accounts()
    if not clients:
        print("❌ لم يتم العثور على أي حسابات نشطة في accounts.json!")
        sys.exit(1)

    if preferred_bot:
        for c in clients:
            if c.name == preferred_bot:
                return c
        print(f"⚠️ البوت المطلوب [{preferred_bot}] غير موجود أو غير مفعل. سيتم استخدام [{clients[0].name}] بدلاً عنه.")

    return clients[0]


def search_and_export_user(
    client: NikoClient,
    display_id: str,
    output_dir: Path,
    fetch_details: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    البحث عن مستخدم برقم Display ID وجلب وحفظ كافة بيانات السيرفر
    """
    clean_id = str(display_id).strip()
    if not clean_id:
        return None

    print(f"\n🔍 جاري البحث عن المستخدم: [{clean_id}] عبر الحساب [{client.name}]...")

    # 1. الاستعلام الأساسي searchUserAndRoom
    res_sr = client.call(
        "vivalive-voice-room",
        "v.v.r.searchUserAndRoom",
        "searchUserAndRoom",
        {"searchId": clean_id, "needFollowInfo": True},
    )

    if not res_sr.ok():
        print(f"❌ فشل الاتصال بالسيرفر: code={res_sr.code}, msg={res_sr.message}")
        logger.error(f"Search API error for {clean_id}: {res_sr.code} - {res_sr.message}")
        return None

    raw_sr_data = res_sr.data if isinstance(res_sr.data, dict) else {}
    user_info = raw_sr_data.get("userInfo")
    user_follow_info = raw_sr_data.get("userFollowInfo")
    room_info = raw_sr_data.get("roomInfo")

    if not user_info:
        print(f"⚠️ لم يتم العثور على أي مستخدم مسجل بالرقم: [{clean_id}]")
        # حفظ نتيجة البحث السلبية للتوثيق
        negative_payload = {
            "searched_at": datetime.now().isoformat(),
            "searcher_bot": client.name,
            "query_id": clean_id,
            "found": False,
            "raw_response": raw_sr_data,
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        neg_file = output_dir / f"{clean_id}_not_found.json"
        neg_file.write_text(json.dumps(negative_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"📁 تم حفظ تقرير عدم العثور في: {neg_file}")
        return None

    # 2. الاستعلام عن تفاصيل البروفايل الكاملة إن أمكن (queryAggregationUserHomeV2)
    details_data: Optional[Dict[str, Any]] = None
    target_user_id = str(user_info.get("userId") or "")
    target_app_id = str(user_info.get("appId") or AR_APP_ID_PRO)

    if fetch_details and target_user_id:
        try:
            home_res = client.get_user_home(target_app_id, target_user_id)
            if home_res.ok() and isinstance(home_res.data, dict):
                details_data = home_res.data
        except Exception as e:
            logger.warning(f"تعذر جلب تفاصيل البروفايل الإضافية للحساب {clean_id}: {e}")

    # استخراج ملخص المعلومات للعرض والحفظ
    gender_num = user_info.get("sex", 0)
    gender_str = "ذكر 👦" if gender_num == 1 else ("أنثى 👧" if gender_num == 2 else "غير محدد")
    nickname = user_info.get("nickName") or "بدون اسم"
    uid = user_info.get("uid") or user_info.get("displayId")
    age = user_info.get("age") or "غير محدد"
    country = user_info.get("regionName") or user_info.get("countryCode") or "غير محدد"

    in_room = False
    room_desc = "خارج الغرف"
    if room_info and isinstance(room_info, dict):
        in_room = True
        r_id = room_info.get("roomId") or room_info.get("cname")
        r_title = room_info.get("title") or room_info.get("roomName") or "غرفة صوتية"
        room_desc = f"متواجد في الغرفة #{r_id} ({r_title})"

    summary = {
        "nickname": nickname,
        "display_id": uid,
        "uid": uid,
        "user_id": target_user_id,
        "app_id": target_app_id,
        "gender": gender_str,
        "gender_code": gender_num,
        "age": age,
        "country": country,
        "country_code": user_info.get("countryCode"),
        "flag_url": user_info.get("flagUrl"),
        "head_img": user_info.get("headImg"),
        "rich_level": user_info.get("richLevel", 0),
        "charm_level": user_info.get("charmLevel", 0),
        "svip_grade": user_info.get("svipGrade", 0),
        "role": user_info.get("role", 0),
        "status": user_info.get("status"),
        "in_room": in_room,
        "room_id": room_info.get("roomId") if in_room and isinstance(room_info, dict) else None,
        "room_name": room_info.get("title") if in_room and isinstance(room_info, dict) else None,
    }

    # تجميع الملف النهائي
    export_payload = {
        "searched_at": datetime.now().isoformat(),
        "searcher_bot": client.name,
        "query_id": clean_id,
        "found": True,
        "summary": summary,
        "server_response": {
            "search_user_and_room": raw_sr_data,
            "aggregation_user_home": details_data,
        },
    }

    # حفظ الملف
    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / f"{clean_id}.json"
    out_file.write_text(json.dumps(export_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # طباعة ملخص أنيق
    print("═" * 60)
    print(f"  👤 الاسم المستعار: {nickname}")
    print(f"  🆔 رقم الـ Display ID: {uid}")
    print(f"  🔑 المعرف الداخلي (User ID): {target_user_id}")
    print(f"  🚻 الجنس: {gender_str}")
    print(f"  🎂 العمر: {age}")
    print(f"  🌍 الدولة: {country} ({user_info.get('countryCode', '')})")
    print(f"  💎 مستوى الثراء: Lv.{user_info.get('richLevel', 0)} | السحر: Lv.{user_info.get('charmLevel', 0)}")
    print(f"  🎙️ حالة التواجد: {room_desc}")
    print(f"  🖼️ الصورة: {user_info.get('headImg', '')}")
    if details_data:
        family = details_data.get("familyInfo")
        if family and isinstance(family, dict) and family.get("familyName"):
            print(f"  🏰 العائلة: {family.get('familyName')} (ID: {family.get('familyId')})")
        followers = details_data.get("anchorInfo", {}).get("fansNum")
        if followers is not None:
            print(f"  👥 عدد المتابعين (Fans): {followers}")
    print("═" * 60)
    print(f"💾 تم حفظ البيانات الكاملة بنجاح في: {out_file}\n")

    return export_payload


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="أداة استعلام وتصدير بيانات مستخدمي Niko وحفظها في ملفات JSON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "display_ids",
        nargs="*",
        help="رقم أو أرقام الحسابات (Display IDs / UIDs) المراد البحث عنها.",
    )
    parser.add_argument(
        "-u",
        "--uid",
        dest="flag_uids",
        action="append",
        help="تحديد رقم حساب بالراية -u (يمكن تكرارها).",
    )
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        help="ملف نصي يحتوي على أرقام الحسابات (رقم في كل سطر).",
    )
    parser.add_argument(
        "-b",
        "--bot",
        type=str,
        default=None,
        help="اسم البوت المستخدم للاستعلام (افتراضياً: أول حساب نشط).",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=_ROOT / "data" / "searched_users",
        help="مجلد تصدير ملفات JSON (افتراضياً: data/searched_users).",
    )
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="تعطيل جلب التفاصيل الإضافية الموسعة (تخفيف الطلبات).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.8,
        help="التأخير بالثواني بين كل استعلام والآخر عند البحث المتعدد (افتراضياً: 0.8 ثانية).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    print("\n" + "═" * 65)
    print(" 🔍 أداة الاستعلام عن مستخدمي Niko وحفظ البيانات (JSON Exporter)")
    print("═" * 65)

    client = get_searcher_client(args.bot)
    print(f"🤖 حساب الاستعلام النشط: [{client.name}] (UID: {client.display_id})")
    print(f"📁 مجلد الحفظ المعتمد: [{args.output_dir}]")

    # جمع قائمة الأرقام المطلوبة
    uids: List[str] = []
    if args.display_ids:
        uids.extend([str(x).strip() for x in args.display_ids if str(x).strip()])
    if args.flag_uids:
        uids.extend([str(x).strip() for x in args.flag_uids if str(x).strip()])

    if args.file:
        if not args.file.exists():
            print(f"❌ ملف الأرقام المحدد غير موجود: {args.file}")
            sys.exit(1)
        lines = args.file.read_text(encoding="utf-8").splitlines()
        for line in lines:
            val = line.strip()
            if val and not val.startswith("#"):
                uids.append(val)

    # إذا لم يُمرر أي رقم عبر سطر الأوامر، نسأل تفاعلياً
    if not uids:
        try:
            user_input = input("\n👉 أدخل رقم الحساب (UID / Display ID) للبحث (أو عدة أرقام مفصولة بمسافة): ").strip()
            if not user_input:
                print("⚠️ لم يتم إدخال أي رقم. إنهاء البرنامج.")
                return
            uids = [x.strip() for x in user_input.split() if x.strip()]
        except (KeyboardInterrupt, EOFError):
            print("\nتم الإلغاء بواسطة المستخدم.")
            return

    # إزالة التكرار مع الحفاظ على الترتيب
    unique_uids = list(dict.fromkeys(uids))
    total = len(unique_uids)
    print(f"\n📊 إجمالي الحسابات المطلوب فحصها: {total}")

    success_count = 0
    not_found_count = 0

    for idx, uid in enumerate(unique_uids, 1):
        if total > 1:
            print(f"\n[{idx}/{total}] معالجة الحساب: {uid}")
        res = search_and_export_user(
            client=client,
            display_id=uid,
            output_dir=args.output_dir,
            fetch_details=not args.no_details,
        )
        if res and res.get("found"):
            success_count += 1
        else:
            not_found_count += 1

        if idx < total and args.delay > 0:
            time.sleep(args.delay)

    print("\n" + "═" * 65)
    print(f"🏁 ملخص العملية: تم العثور على {success_count} حساب | لم يتم العثور على {not_found_count}")
    print(f"📁 جميع النتائج محفوظة بتنسيق JSON في: {args.output_dir}")
    print("═" * 65 + "\n")


if __name__ == "__main__":
    main()
