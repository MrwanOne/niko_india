#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════╗
║               niko_chat.py — سكربت الدردشة وإرسال الهدايا                 ║
║         التواصل المباشر مع الحسابات وإرسال الهدايا عبر Niko Party         ║
╠══════════════════════════════════════════════════════════════════════════╣
║  الاستخدام من سطر الأوامر:                                               ║
║                                                                          ║
║  1. البحث عن حساب برقم الـ UID / Display ID:                             ║
║     python3 niko_chat.py search 12345678                                 ║
║                                                                          ║
║  2. إرسال رسالة دردشة:                                                   ║
║     python3 niko_chat.py msg 12345678 "مرحباً كيف حالك؟" [bot_name]     ║
║                                                                          ║
║  3. إلقاء التحية (Say Hi):                                               ║
║     python3 niko_chat.py greet 12345678 [bot_name]                       ║
║                                                                          ║
║  4. عرض قائمة الهدايا المتاحة في السيرفر:                                ║
║     python3 niko_chat.py gifts [bot_name]                                ║
║                                                                          ║
║  5. إرسال هدية إلى الحساب:                                               ║
║     python3 niko_chat.py gift 12345678 <GOODS_ID> [NUM] [PRICE] [bot]    ║
║     مثال: python3 niko_chat.py gift 12345678 1001 1 10 bot1             ║
║                                                                          ║
║  6. جلسة دردشة تفاعلية مستمرة:                                           ║
║     python3 niko_chat.py chat 12345678 [bot_name]                        ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import os
import sys
import json
import time
from typing import Optional, Dict, Any, List

# ─── المسار الديناميكي للحزمة ────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from niko_client import (
    NikoClient,
    load_accounts,
    AR_APP_ID_PRO,
    NikoResponse,
)

# ─── قائمة هدايا قياسية سريعة (Fallback) ───────────────────────────────────
DEFAULT_GIFTS = [
    {"id": "19123", "name": "عباد الشمس 🌻", "price": 40, "charm": 40, "icon": "🌻"},
    {"id": "25006", "name": "مقلاة 🍳", "price": 50, "charm": 50, "icon": "🍳"},
    {"id": "3273", "name": "فراولة 🍓", "price": 50, "charm": 50, "icon": "🍓"},
    {"id": "19970", "name": "طاحونة هوائية 🪁", "price": 60, "charm": 60, "icon": "🪁"},
    {"id": "17835", "name": "نجمة لامعة ⭐", "price": 100, "charm": 100, "icon": "⭐"},
    {"id": "15437", "name": "عصير منعش 🍹", "price": 100, "charm": 100, "icon": "🍹"},
    {"id": "26031", "name": "ضوء ملوّن 🎆", "price": 10000, "charm": 10000, "icon": "🎆"},
]


def get_default_sender_client(bot_name: Optional[str] = None, prefer_sex: Optional[int] = None) -> NikoClient:
    """الحصول على كائن NikoClient للبوت المحدد أو أول بوت جاهز متاح"""
    if bot_name:
        return load_accounts(bot_name)

    accs = load_accounts(only_enabled=True)
    if not isinstance(accs, list):
        accs = [accs]

    ready_accs = [a for a in accs if a.is_ready()]
    if not ready_accs:
        if accs:
            return accs[0]
        raise RuntimeError("لا يوجد أي حساب معرف في accounts.json. يرجى إنشاء حساب أولاً.")

    if prefer_sex is not None:
        compat = [a for a in ready_accs if getattr(a, "sex", 1) == prefer_sex]
        if compat:
            return compat[0]

    return ready_accs[0]


def resolve_target_user(client: NikoClient, display_id: str) -> Optional[Dict[str, Any]]:
    """
    البحث عن المستخدم عبر display_id وتحويله إلى بيانات كاملة
    يعيد: {userId, appId, nickname, displayId, uid, headImg, level, sex, roomId, roomTitle}
    """
    resp = client.search_user(display_id)
    if not resp.ok() or not resp.data:
        return None

    data = resp.data
    user_info = data
    room_id = ""
    room_title = ""

    if isinstance(data, dict):
        if "userInfo" in data and isinstance(data["userInfo"], dict):
            user_info = data["userInfo"]
        if "roomInfo" in data and isinstance(data["roomInfo"], dict):
            room_obj = data["roomInfo"]
            room_id = str(room_obj.get("roomId") or room_obj.get("cname") or "")
            room_title = str(room_obj.get("title") or room_obj.get("roomName") or "")

        user_id_val = str(user_info.get("userId") or "")
        app_id_val = str(user_info.get("appId") or AR_APP_ID_PRO)
        uid_val = int(user_info.get("uid") or user_info.get("id") or 0)

        is_followed = False
        can_greet = True
        is_friend = False

        if user_id_val:
            try:
                home_res = client.get_user_home(app_id_val, user_id_val)
                if home_res.ok() and isinstance(home_res.data, dict):
                    is_followed = bool(home_res.data.get("isFollowed", False))
                    anchor = home_res.data.get("anchorInfo") or {}
                    can_greet = bool(anchor.get("canGreetFlag", True))
                if is_followed and uid_val:
                    is_friend = client.check_is_friend(uid_val)
            except Exception:
                pass

        return {
            "userId": user_id_val,
            "appId": app_id_val,
            "nickname": str(user_info.get("nickname") or user_info.get("nickName") or "مستخدم نايسو"),
            "displayId": int(user_info.get("displayId") or display_id),
            "uid": uid_val,
            "headImg": str(user_info.get("headImg") or ""),
            "level": int(user_info.get("level") or 1),
            "sex": (lambda s: 0 if s in (0, 2, "0", "2", "female") else 1)(user_info.get("sex")),
            "countryCode": str(user_info.get("countryCode") or ""),
            "roomId": room_id,
            "roomTitle": room_title,
            "isFollowed": is_followed,
            "isFriend": is_friend,
            "canGreet": can_greet
        }
    return None


def fetch_gifts_catalog(client: NikoClient) -> List[Dict[str, Any]]:
    """جلب قائمة الهدايا من السيرفر أو استخدام القائمة الافتراضية عند التعذر"""
    try:
        resp = client.query_gifts(lang="ar")
        if resp.ok() and isinstance(resp.data, list) and len(resp.data) > 0:
            catalog: List[Dict[str, Any]] = []
            for tab in resp.data:
                tab_name = tab.get("tab", "الهدايا")
                goods_list = tab.get("goods", [])
                for g in goods_list:
                    dto = g.get("goodsDto") or g
                    gid = str(dto.get("id") or dto.get("goodsId") or "")
                    if not gid:
                        continue
                    catalog.append({
                        "id": gid,
                        "name": str(dto.get("title") or dto.get("name") or f"هدية #{gid}"),
                        "price": int(dto.get("price") or 10),
                        "charm": int(dto.get("charm") or 0),
                        "tab": tab_name,
                        "icon": str(dto.get("url") or "🎁"),
                    })
            if catalog:
                return catalog
    except Exception:
        pass
    return DEFAULT_GIFTS


# ─── العمليات الرئيسية ───────────────────────────────────────────────────────

def cmd_search(display_id: str, bot_name: Optional[str] = None):
    """البحث عن حساب وطباعة معلوماته"""
    client = get_default_sender_client(bot_name)
    print(f"\n🔍 جاري البحث عن الحساب برقم [{display_id}] باستخدام البوت [{client.name}]...")
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على أي حساب مسجل برقم: {display_id}")
        return

    gender = "ذكر 👦" if user.get("sex") == 1 else "أنثى 👧"
    status_str = "🤝 أصدقاء متبادلون" if user.get("isFriend") else ("✓ تتابعه" if user.get("isFollowed") else "غير متابع")
    room_str = f"#{user['roomId']} ({user.get('roomTitle','')})" if user.get("roomId") else "غير متواجد بغرفة"
    print("\n" + "═" * 50)
    print(f"  👤 الاسم المستعار: {user.get('nickname')}")
    print(f"  🆔 رقم الحساب:   {user.get('displayId')}")
    print(f"  🔢 الـ UID:        {user.get('uid')}")
    print(f"  🔑 الـ User ID:    {user.get('userId')}")
    print(f"  🌐 App ID:         {user.get('appId')}")
    print(f"  ⭐ المستوى:       Lv.{user.get('level')}")
    print(f"  🚻 الجنس:         {gender}")
    print(f"  🤝 حالة العلاقة:  {status_str}")
    print(f"  🎙️ حالة الغرفة:   {room_str}")
    print("═" * 50 + "\n")


def cmd_follow(display_id: str, bot_name: Optional[str] = None):
    """متابعة مستخدم أو مذيع"""
    client = get_default_sender_client(bot_name)
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    resp = client.follow_user(user["appId"], user["userId"])
    if resp.ok():
        print(f"✔ تمت متابعة {user['nickname']} بنجاح بواسطة {client.nickname or client.name}!")
    else:
        print(f"❌ فشل المتابعة: {resp.message} (كود: {resp.code})")


def cmd_unfollow(display_id: str, bot_name: Optional[str] = None):
    """إلغاء متابعة مستخدم أو مذيع"""
    client = get_default_sender_client(bot_name)
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    resp = client.unfollow_user(user["appId"], user["userId"])
    if resp.ok():
        print(f"✔ تم إلغاء متابعة {user['nickname']} بنجاح بواسطة {client.nickname or client.name}!")
    else:
        print(f"❌ فشل إلغاء المتابعة: {resp.message} (كود: {resp.code})")


def cmd_msg(display_id: str, message: str, bot_name: Optional[str] = None):
    """إرسال رسالة دردشة خاصة إلى حساب معين"""
    client = get_default_sender_client(bot_name)
    print(f"🔍 التحقق من معرّف الحساب [{display_id}]...")
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    # اختيار بوت متوافق إذا لم يحدد المستخدم بوتاً معيناً وكان المستهدف خارج الغرف
    if not bot_name and not user.get("roomId") and user.get("sex"):
        needed_sex = 2 if user["sex"] == 1 else 1
        client = get_default_sender_client(prefer_sex=needed_sex)

    print(f"💬 إرسال الرسالة من [{client.name}] إلى [{user['nickname']}]...")
    resp = client.send_chat_message(
        target_user_id=user["userId"],
        content=message,
        target_app_id=user.get("appId", AR_APP_ID_PRO),
        room_id=user.get("roomId", "")
    )

    if resp.ok():
        print(f"✅ تم تسليم الرسالة بنجاح إلى {user['nickname']}!")
        print(f"   الرسالة: \"{message}\"")
    else:
        err = resp.message
        if resp.code == 3002139:
            err = "Pay chat not allow (المراسلة المباشرة بين نفس الجنس غير مسموحة بنظام نايسو — استخدم بوتاً من الجنس الآخر مثل bot2 أو أرسل هدية)"
        print(f"❌ فشل إرسال الرسالة: {err} (كود: {resp.code})")


def cmd_greet(display_id: str, bot_name: Optional[str] = None):
    """إلقاء التحية ومراسلة الحساب (Say Hi)"""
    client = get_default_sender_client(bot_name)
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    # اختيار بوت متوافق تلقائياً
    if not bot_name and user.get("sex"):
        needed_sex = 2 if user["sex"] == 1 else 1
        client = get_default_sender_client(prefer_sex=needed_sex)

    print(f"👋 إلقاء التحية من [{client.name}] إلى [{user['nickname']}]...")
    resp = client.send_greet(
        target_user_id=user["userId"],
        target_app_id=user.get("appId", AR_APP_ID_PRO)
    )
    if resp.ok():
        print(f"✅ تم إلقاء التحية بنجاح على {user['nickname']}!")
    else:
        err = resp.message
        if resp.code == 3002139:
            err = "Pay chat not allow (المراسلة المباشرة بين نفس الجنس غير مسموحة بنظام نايسو — استخدم بوتاً من الجنس الآخر مثل bot2 أو أرسل هدية)"
        print(f"❌ فشل إلقاء التحية: {err} (كود: {resp.code})")


def cmd_gifts(bot_name: Optional[str] = None):
    """عرض قائمة الهدايا المتاحة"""
    client = get_default_sender_client(bot_name)
    print(f"\n🎁 جاري جلب كتالوج الهدايا المتاح في السيرفر...")
    gifts = fetch_gifts_catalog(client)
    print(f"\n📋 قائمة الهدايا ({len(gifts)} هدية):\n")
    print(f"  {'المعرّف':<8} | {'اسم الهدية':<25} | {'السعر (ذهب)':<12} | {'السحر'}")
    print("  " + "─" * 60)
    for g in gifts:
        print(f"  {g['id']:<8} | {g['name']:<25} | {g['price']:<12} | +{g.get('charm', 0)}")
    print("\n  💡 لإرسال هدية: python3 niko_chat.py gift <UID> <ID> [NUM]\n")


def cmd_gift(display_id: str, goods_id: str, num: int = 1, price: int = 10, bot_name: Optional[str] = None):
    """إرسال هدية إلى الحساب المحدد"""
    client = get_default_sender_client(bot_name)
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    # فحص رصيد البوت أولاً
    bal = client.get_balance()
    coins = 0
    if bal.ok() and isinstance(bal.data, dict):
        coins = bal.data.get("coinNum", 0)
        print(f"🪙 رصيد البوت [{client.name}]: {coins:,} عملة ذهبية")

    total_cost = int(price) * int(num)
    if coins < total_cost:
        print(f"⚠️  تحذير: رصيد البوت ({coins}) قد لا يكفي تكلفة الهدايا ({total_cost} ذهب).")

    print(f"🎁 إرسال هدية (ID: {goods_id} × {num}) إلى [{user['nickname']}]...")
    resp = client.send_gift(
        target_user_id=user["userId"],
        goods_id=goods_id,
        goods_num=num,
        price=price,
        target_app_id=user.get("appId", AR_APP_ID_PRO),
        target_name=user.get("nickname", "")
    )

    if resp.ok():
        print(f"🎉 تم إرسال الهدية بنجاح إلى {user['nickname']}!")
        # تحديث رصيد البوت بعد الإرسال
        time.sleep(0.3)
        bal_after = client.get_balance()
        if bal_after.ok() and isinstance(bal_after.data, dict):
            new_coins = bal_after.data.get("coinNum", 0)
            print(f"🪙 الرصيد المتبقي: {new_coins:,} ذهب (تم خصم {coins - new_coins:,})")
    else:
        print(f"❌ فشل إرسال الهدية: {resp.message} (كود: {resp.code})")


def cmd_interactive_chat(display_id: str, bot_name: Optional[str] = None):
    """بدء جلسة دردشة تفاعلية ومباشرة من التيرمنال"""
    client = get_default_sender_client(bot_name)
    user = resolve_target_user(client, display_id)
    if not user or not user.get("userId"):
        print(f"❌ لم يتم العثور على الحساب: {display_id}")
        return

    print("\n" + "═" * 60)
    print(f"💬 بدء جلسة دردشة تفاعلية مع: {user['nickname']} (UID: {user['displayId']})")
    print(f"🤖 الحساب المُرسل: {client.name} ({client.nickname})")
    print("─" * 60)
    print("الأوامر المتاحة داخل الجلسة:")
    print("  /greet                     - إلقاء التحية")
    print("  /gift <goods_id> [num]    - إرسال هدية")
    print("  /gifts                     - استعراض الهدايا")
    print("  /balance                   - فحص رصيد البوت")
    print("  /exit أو /quit             - الخروج من المحادثة")
    print("═" * 60 + "\n")

    while True:
        try:
            prompt = input(f"[{client.name} -> {user['nickname']}] > ").strip()
            if not prompt:
                continue
            if prompt in ("/exit", "/quit", "exit", "quit"):
                print("👋 تم إنهاء جلسة الدردشة.")
                break
            elif prompt == "/greet":
                r = client.send_greet(user["userId"], user["appId"])
                print(f"   👋 {'تم إلقاء التحية بنجاح' if r.ok() else 'فشل: ' + r.message}")
            elif prompt == "/gifts":
                cmd_gifts(client.name)
            elif prompt == "/balance":
                b = client.get_balance()
                coins = b.data.get("coinNum", 0) if b.ok() and isinstance(b.data, dict) else "?"
                print(f"   🪙 رصيد الذهب الحالي: {coins}")
            elif prompt.startswith("/gift"):
                parts = prompt.split()
                if len(parts) < 2:
                    print("   ⚠️ الاستخدام: /gift <goods_id> [num]")
                else:
                    gid = parts[1]
                    num = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
                    r = client.send_gift(user["userId"], gid, goods_num=num, target_app_id=user["appId"], target_name=user["nickname"])
                    print(f"   🎁 {'تم إرسال الهدية بنجاح' if r.ok() else 'فشل: ' + r.message}")
            else:
                r = client.send_chat_message(user["userId"], prompt, user["appId"])
                if r.ok():
                    print(f"   ✔ تم الإرسال")
                else:
                    print(f"   ❌ فشل الإرسال: {r.message}")
        except (KeyboardInterrupt, EOFError):
            print("\n👋 تم إنهاء جلسة الدردشة.")
            break


# ─── موزع سطر الأوامر (CLI Dispatcher) ───────────────────────────────────────
def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1].lower()

    if cmd == "search":
        if len(sys.argv) < 3:
            print("الاستخدام: python3 niko_chat.py search <UID>")
            return
        bot = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_search(sys.argv[2], bot)

    elif cmd in ("msg", "send"):
        if len(sys.argv) < 4:
            print("الاستخدام: python3 niko_chat.py msg <UID> \"نص الرسالة\" [bot_name]")
            return
        bot = sys.argv[4] if len(sys.argv) > 4 else None
        cmd_msg(sys.argv[2], sys.argv[3], bot)

    elif cmd in ("greet", "hi"):
        if len(sys.argv) < 3:
            print("الاستخدام: python3 niko_chat.py greet <UID> [bot_name]")
            return
        bot = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_greet(sys.argv[2], bot)

    elif cmd == "follow":
        if len(sys.argv) < 3:
            print("الاستخدام: python3 niko_chat.py follow <UID> [bot_name]")
            return
        bot = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_follow(sys.argv[2], bot)

    elif cmd == "unfollow":
        if len(sys.argv) < 3:
            print("الاستخدام: python3 niko_chat.py unfollow <UID> [bot_name]")
            return
        bot = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_unfollow(sys.argv[2], bot)

    elif cmd == "gifts":
        bot = sys.argv[2] if len(sys.argv) > 2 else None
        cmd_gifts(bot)

    elif cmd == "gift":
        if len(sys.argv) < 4:
            print("الاستخدام: python3 niko_chat.py gift <UID> <GOODS_ID> [NUM] [PRICE] [bot_name]")
            return
        uid = sys.argv[2]
        gid = sys.argv[3]
        num = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 1
        price = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() else 10
        bot = sys.argv[6] if len(sys.argv) > 6 else None
        cmd_gift(uid, gid, num, price, bot)

    elif cmd == "chat":
        if len(sys.argv) < 3:
            print("الاستخدام: python3 niko_chat.py chat <UID> [bot_name]")
            return
        bot = sys.argv[3] if len(sys.argv) > 3 else None
        cmd_interactive_chat(sys.argv[2], bot)

    else:
        print(f"❌ أمر غير معروف: {cmd}")
        print(__doc__)


if __name__ == "__main__":
    main()
