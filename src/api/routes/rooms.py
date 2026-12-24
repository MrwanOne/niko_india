"""
src/api/routes/rooms.py — نقاط التحكم بالغرف والمقاعد (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_client import load_accounts, AR_APP_ID_PRO, save_account_session
from niko_chat import get_default_sender_client
from src.api.routes.bots import (
    _balances_cache,
    _cache_lock,
    deduct_bot_coins_cache,
    fetch_and_cache_bot_balance,
    update_bot_balance_cache,
)
from src.api.routes.logs import broadcast_event, log_event, publish_room_event
from src.utils.logger import logger

router = APIRouter(tags=["rooms"])


@router.post("/room/search")
async def api_room_search(request: Request) -> Dict[str, Any]:
    """البحث عن غرفة بالرقم أو المعرّف واستخراج بياناتها الكاملة."""
    payload = await request.json()
    query = str(payload.get("query", "")).strip()
    bot_name = str(payload.get("bot", "")).strip() or None

    if not query:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رقم الغرفة للبحث"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔍 البحث عن الغرفة [{query}] بواسطة [{client.nickname or client.name}]...")
        logger.info(f"🔍 البحث عن الغرفة [{query}] بواسطة [{client.nickname or client.name}]...")
        resp = await asyncio.to_thread(client.search_room, query)
        if not resp.ok() or not resp.data or not isinstance(resp.data, dict):
            log_event(f"❌ لم يتم العثور على غرفة برقم [{query}]")
            logger.warning(f"❌ لم يتم العثور على غرفة برقم [{query}]")
            return JSONResponse(
                status_code=404,
                content={
                    "success": False,
                    "message": f"لم يتم العثور على أي غرفة برقم: {query} (أو الغرفة غير متاحة)",
                },
            )

        r = resp.data
        room_id = str(r.get("roomId") or r.get("cname") or query).split("_")[0]
        room_data = {
            "roomId": room_id,
            "title": str(r.get("title") or r.get("roomName") or f"غرفة #{room_id}"),
            "cover": str(r.get("cover") or r.get("avatarUrl") or r.get("liveCover") or ""),
            "userName": str(r.get("userName") or r.get("anchorName") or r.get("nickname") or "المضيف"),
            "userId": str(r.get("userId") or r.get("anchorUserId") or ""),
            "uid": int(r.get("uid") or r.get("displayId") or 0),
            "onlineNumber": int(r.get("onlineNumber") or r.get("numbers") or r.get("onlineUserNum") or 0),
            "hasRedPacket": bool(r.get("hasRedPacket", False)),
            "announcement": str(r.get("announcement", "") or ""),
            "passwordRequired": bool((r.get("pwdLevelLimit") or 0) > 0 or r.get("password")),
            "countryCode": str(r.get("countryCode") or ""),
        }

        log_event(f"✅ تم العثور على الغرفة: {room_data['title']} (رقم: {room_data['roomId']}) | المتواجدين: {room_data['onlineNumber']}")
        logger.info(f"✅ تم العثور على الغرفة: {room_data['title']} (رقم: {room_data['roomId']}) | المتواجدين: {room_data['onlineNumber']}")
        return {"success": True, "room": room_data}
    except Exception as e:
        log_event(f"خطأ أثناء البحث عن الغرفة: {e}")
        logger.error(f"خطأ أثناء البحث عن الغرفة: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.get("/room/popular")
async def api_room_popular() -> Dict[str, Any]:
    """جلب قائمة الغرف الشائعة والنشطة حالياً."""
    try:
        client = await asyncio.to_thread(get_default_sender_client)
        resp = await asyncio.to_thread(client.query_popular_rooms, page_no=1, page_size=15)
        rooms_out = []
        if resp.ok() and isinstance(resp.data, list):
            for r in resp.data:
                if not isinstance(r, dict):
                    continue
                room_id = str(r.get("roomId") or "").split("_")[0]
                if not room_id:
                    continue
                rooms_out.append({
                    "roomId": room_id,
                    "title": str(r.get("title") or f"غرفة #{room_id}"),
                    "cover": str(r.get("cover") or r.get("avatarUrl") or ""),
                    "userName": str(r.get("userName") or "المضيف"),
                    "onlineNumber": int(r.get("onlineNumber") or r.get("numbers") or 0),
                    "hasRedPacket": bool(r.get("hasRedPacket", False)),
                })
        return {"success": True, "rooms": rooms_out}
    except Exception as e:
        logger.error(f"خطأ في جلب الغرف الشائعة: {e}")
        return {"success": False, "message": str(e), "rooms": []}


@router.post("/room/enter")
async def api_room_enter(request: Request) -> Dict[str, Any]:
    """دخول حساب واحد أو عدة حسابات إلى الغرفة المحددة."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    selected_accounts = payload.get("accounts", [])
    password = str(payload.get("password", "")).strip()

    if not room_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى تحديد رقم الغرفة"})

    all_clients = await asyncio.to_thread(load_accounts)
    if not all_clients:
        return JSONResponse(status_code=400, content={"success": False, "message": "لا توجد أي حسابات محملة"})

    if selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    if not target_clients:
        return JSONResponse(status_code=400, content={"success": False, "message": "لم يتم العثور على الحسابات المحددة"})

    results = []
    success_count = 0
    fail_count = 0

    log_event(f"🚪 جاري إدخال {len(target_clients)} حسابات إلى الغرفة [#{room_id}]...")
    logger.info(f"🚪 جاري إدخال {len(target_clients)} حسابات إلى الغرفة [#{room_id}]...")

    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(1.8, 4.2))
        try:
            r = await asyncio.to_thread(client.enter_room, room_id, password=password)
            name_label = client.nickname or client.name
            if r.ok():
                await asyncio.to_thread(save_account_session, client.name, room_id=room_id)
                await asyncio.sleep(random.uniform(0.3, 0.55))
                try:
                    host_uid = str(r.data.get("userId", "") if isinstance(r.data, dict) else "")
                    host_aid = str(r.data.get("appId", "") if isinstance(r.data, dict) else "")
                    await asyncio.to_thread(client.notify_enter_room, room_id, host_user_id=host_uid, host_app_id=host_aid)
                except Exception as ex:
                    logger.debug(f"تنبيه إشعار الدخول للمضيف: {ex}")

                success_count += 1
                results.append({
                    "name": client.name,
                    "nickname": name_label,
                    "success": True,
                    "message": "تم الدخول بنجاح",
                })
                log_event(f"✅ دخل الحساب [{name_label}] إلى الغرفة [#{room_id}]")
                logger.info(f"✅ دخل الحساب [{name_label}] إلى الغرفة [#{room_id}]")
                # حدث مراقب الغرف في الواجهة (room_event)
                publish_room_event(
                    "enter",
                    f"دخل الحساب [{name_label}] إلى الغرفة [#{room_id}]",
                    {"room_id": room_id, "bot": client.name},
                )
            else:
                fail_count += 1
                msg = r.message or "فشل الدخول"
                results.append({
                    "name": client.name,
                    "nickname": name_label,
                    "success": False,
                    "message": msg,
                })
                log_event(f"⚠️ تعذر دخول الحساب [{name_label}]: {msg}")
                logger.warning(f"⚠️ تعذر دخول الحساب [{name_label}]: {msg}")
        except Exception as e:
            fail_count += 1
            name_label = client.nickname or client.name
            results.append({
                "name": client.name,
                "nickname": name_label,
                "success": False,
                "message": str(e),
            })

    return {
        "success": success_count > 0,
        "room_id": room_id,
        "results": results,
        "success_count": success_count,
        "fail_count": fail_count,
        "summary": f"تم دخول {success_count} حساب بنجاح من أصل {len(target_clients)}",
    }


@router.post("/room/leave")
async def api_room_leave(request: Request) -> Dict[str, Any]:
    """خروج الحسابات المحددة أو جميع الحسابات من الغرف."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip() or None
    selected_accounts = payload.get("accounts", [])
    leave_all = bool(payload.get("all", False))

    all_clients = await asyncio.to_thread(load_accounts)
    if not all_clients:
        return JSONResponse(status_code=400, content={"success": False, "message": "لا توجد أي حسابات محملة"})

    if leave_all or selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    results = []
    log_event(f"🚪 جاري إخراج {len(target_clients)} حسابات من الغرفة...")
    logger.info(f"🚪 جاري إخراج {len(target_clients)} حسابات من الغرفة...")

    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(1.2, 3.2))
        try:
            await asyncio.to_thread(client.leave_room, room_id)
            await asyncio.to_thread(save_account_session, client.name, room_id=None)
            name_label = client.nickname or client.name
            results.append({
                "name": client.name,
                "nickname": name_label,
                "success": True,
                "message": "تم الخروج بنجاح",
            })
            # حدث مراقب الغرف في الواجهة (room_event)
            publish_room_event(
                "leave",
                f"خرج الحساب [{name_label}] من الغرفة [#{room_id or 'الحالية'}]",
                {"room_id": room_id or "", "bot": client.name},
            )
        except Exception as e:
            results.append({
                "name": client.name,
                "nickname": client.nickname or client.name,
                "success": False,
                "message": str(e),
            })

    log_event(f"✅ تم تنفيذ أمر الخروج لـ {len(target_clients)} حسابات بنجاح.")
    logger.info(f"✅ تم تنفيذ أمر الخروج لـ {len(target_clients)} حسابات بنجاح.")
    return {
        "success": True,
        "results": results,
        "count": len(target_clients),
    }


@router.post("/room/send_msg")
async def api_room_send_msg(request: Request) -> Dict[str, Any]:
    """إرسال رسالة في الشات العام للغرفة من الحسابات المحددة."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    content = str(payload.get("content", "")).strip()
    selected_accounts = payload.get("accounts", [])
    bot_name = str(payload.get("bot", "")).strip() or None

    if not room_id or not content:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "رقم الغرفة ونص الرسالة مطلوبان"},
        )

    try:
        all_clients = await asyncio.to_thread(load_accounts)
    except Exception as e:
        logger.error(f"فشل تحميل الحسابات: {e}")
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if not all_clients:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if bot_name:
        target_clients = [c for c in all_clients if c.name == bot_name]
    elif selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    results = []
    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(3.0, 6.5))
        try:
            r = await asyncio.to_thread(client.send_room_message, room_id, content)
            name_label = client.nickname or client.name
            results.append({
                "name": client.name,
                "nickname": name_label,
                "success": r.ok(),
                "message": "تم الإرسال" if r.ok() else (r.message or "فشل"),
            })
            if r.ok():
                log_event(f"💬 أرسل الحساب [{name_label}] في الغرفة [#{room_id}]: {content}")
                logger.info(
                    f"💬 أرسل [{name_label}] في الغرفة [#{room_id}]: {content[:30]}..."
                )
                # حدث مراقب الغرف في الواجهة (room_event)
                publish_room_event(
                    "msg",
                    f"أرسل [{name_label}] في الغرفة [#{room_id}]: {content[:60]}",
                    {"room_id": room_id, "bot": client.name},
                )
        except Exception as e:
            results.append({
                "name": client.name,
                "nickname": client.nickname or client.name,
                "success": False,
                "message": str(e),
            })

    return {"success": True, "results": results}


@router.get("/room/seats")
async def api_room_seats(request: Request) -> Dict[str, Any]:
    """جلب مقاعد الغرفة الصوتية وحالة كل مقعد (شاغر / مشغول بالمستخدمين)."""
    room_id = str(request.query_params.get("room_id", "")).strip()
    bot_name = str(request.query_params.get("bot", "")).strip() or None
    if not room_id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "رقم الغرفة مطلوب"},
        )

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        resp = await asyncio.to_thread(client.query_room_seats, room_id)
        seats: list = []
        if resp.ok() and isinstance(resp.data, list):
            for s in resp.data:
                if not isinstance(s, dict):
                    continue
                order_no = int(s.get("orderNo") or 0)
                status = int(s.get("status") or 0)
                user_id = str(s.get("userId") or "")
                user_name = str(s.get("userName") or s.get("nickname") or "")
                uid = int(s.get("uid") or 0)
                head_img = str(s.get("avatarUrl") or s.get("headImg") or "")
                gender = int(s.get("gender") or 1)
                gift_points = int(s.get("giftPoints") or 0)
                mute = int(s.get("mute") or 0)

                seats.append({
                    "orderNo": order_no,
                    "status": status,
                    "isOccupied": status == 1 and bool(user_id),
                    "isLocked": status == 2,
                    "userId": user_id,
                    "userName": user_name,
                    "uid": uid,
                    "headImg": head_img,
                    "gender": gender,
                    "giftPoints": gift_points,
                    "mute": mute,
                })
        # بث seat_update للوحة والهاتف بعد كل جلب ناجح (fire-and-forget)
        asyncio.create_task(broadcast_event("seat_update", {"room_id": room_id, "seats": seats}))
        return {"success": True, "room_id": room_id, "seats": seats}
    except Exception as e:
        logger.error(f"خطأ في جلب مقاعد الغرفة: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "message": str(e), "seats": []},
        )


@router.post("/room/take_mic")
async def api_room_take_mic(request: Request) -> Dict[str, Any]:
    """صعود الحسابات المحددة إلى مقاعد الميكروفون المتاحة في الغرفة."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    order_no = int(payload.get("seat_no", 0))
    selected_accounts = payload.get("accounts", [])
    bot_name = str(payload.get("bot", "")).strip() or None

    if not room_id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "رقم الغرفة مطلوب"},
        )

    try:
        all_clients = await asyncio.to_thread(load_accounts)
    except Exception as e:
        logger.error(f"فشل تحميل الحسابات: {e}")
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if not all_clients:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if bot_name:
        target_clients = [c for c in all_clients if c.name == bot_name]
    elif selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    if not target_clients:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لم يتم العثور على الحسابات المحددة"},
        )

    # جلب المقاعد الشاغرة إن كان order_no == 0
    available_seats = []
    if order_no == 0:
        try:
            s_resp = await asyncio.to_thread(target_clients[0].query_room_seats, room_id)
            if s_resp.ok() and isinstance(s_resp.data, list):
                for s in s_resp.data:
                    if isinstance(s, dict) and int(s.get("status") or 0) == 0:
                        available_seats.append(int(s.get("orderNo") or 0))
        except Exception:
            pass
        if not available_seats:
            available_seats = list(range(1, 9))

    results = []
    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(2.0, 4.5))

        if order_no > 0:
            target_seat = order_no
        else:
            target_seat = (
                available_seats[idx % len(available_seats)]
                if available_seats
                else (idx + 1)
            )

        try:
            r = await asyncio.to_thread(client.take_mic, room_id, target_seat)
            name_label = client.nickname or client.name
            is_apply_queue = r.ok() and getattr(r, "code", 0) == 200 and not r.data
            msg = (
                f"تم الصعود إلى المايك #{target_seat}"
                if r.ok()
                else (r.message or "تعذر الصعود للمايك")
            )
            if is_apply_queue:
                msg = f"تم تقديم طلب صعود المايك لقائمة الانتظار بنجاح (الغرفة بوضع التطبيق)"

            results.append({
                "name": client.name,
                "nickname": name_label,
                "seat_no": target_seat,
                "success": r.ok(),
                "is_apply": is_apply_queue,
                "message": msg,
            })
            if r.ok():
                log_event(f"🎙️ {name_label}: {msg} في الغرفة [#{room_id}]")
                # حدث مراقب الغرف في الواجهة (room_event)
                publish_room_event(
                    "mic",
                    f"{name_label}: {msg} في الغرفة [#{room_id}]",
                    {"room_id": room_id, "bot": client.name, "seat_no": target_seat, "is_apply": is_apply_queue},
                )
            else:
                log_event(f"⚠️ تعذر صعود الحساب [{name_label}] للمايك #{target_seat}: {r.message}")
        except Exception as e:
            results.append({
                "name": client.name,
                "nickname": client.nickname or client.name,
                "seat_no": target_seat,
                "success": False,
                "message": str(e),
            })

    return {"success": True, "results": results}


@router.post("/room/apply_mic")
async def api_room_apply_mic(request: Request) -> Dict[str, Any]:
    """تقديم طلب صعود إلى قائمة انتظار المايك للغرف الإشرافية/المقفلة (eventType=2011)."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    selected_accounts = payload.get("accounts", [])
    bot_name = str(payload.get("bot", "")).strip() or None

    if not room_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "رقم الغرفة مطلوب"})

    try:
        all_clients = await asyncio.to_thread(load_accounts)
    except Exception as e:
        return JSONResponse(status_code=400, content={"success": False, "message": str(e)})

    if bot_name:
        target_clients = [c for c in all_clients if c.name == bot_name]
    elif selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    if not target_clients:
        return JSONResponse(status_code=400, content={"success": False, "message": "لم يتم العثور على حسابات"})

    results = []
    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(1.0, 2.5))
        try:
            r = await asyncio.to_thread(client.apply_mic, room_id)
            name_label = client.nickname or client.name
            results.append({
                "name": client.name,
                "nickname": name_label,
                "success": r.ok(),
                "message": "تم تقديم طلب صعود المايك بنجاح" if r.ok() else (r.message or "فشل الطلب"),
            })
            if r.ok():
                log_event(f"✋ قدّم [{name_label}] طلب صعود المايك في الغرفة [#{room_id}]")
        except Exception as e:
            results.append({"name": client.name, "success": False, "message": str(e)})

    return {"success": True, "results": results}


@router.post("/room/leave_mic")
async def api_room_leave_mic(request: Request) -> Dict[str, Any]:
    """نزول الحسابات المحددة من مقاعد الميكروفون."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    order_no = int(payload.get("seat_no", 0))
    selected_accounts = payload.get("accounts", [])
    bot_name = str(payload.get("bot", "")).strip() or None

    if not room_id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "رقم الغرفة مطلوب"},
        )

    try:
        all_clients = await asyncio.to_thread(load_accounts)
    except Exception as e:
        logger.error(f"فشل تحميل الحسابات: {e}")
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if not all_clients:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "لا توجد أي حسابات محملة"},
        )

    if bot_name:
        target_clients = [c for c in all_clients if c.name == bot_name]
    elif selected_accounts == "all" or not selected_accounts:
        target_clients = all_clients
    else:
        target_clients = [c for c in all_clients if c.name in selected_accounts]

    results = []
    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(1.5, 3.0))
        try:
            r = await asyncio.to_thread(client.leave_mic, room_id, order_no)
            name_label = client.nickname or client.name
            results.append({
                "name": client.name,
                "nickname": name_label,
                "success": r.ok(),
                "message": (
                    "تم النزول من المايك بنجاح"
                    if r.ok()
                    else (r.message or "فشل النزول")
                ),
            })
            if r.ok():
                log_event(f"🚪 نزل الحساب [{name_label}] من المايك في الغرفة [#{room_id}]")
        except Exception as e:
            results.append({
                "name": client.name,
                "nickname": client.nickname or client.name,
                "success": False,
                "message": str(e),
            })

    log_event(f"✅ تم تنفيذ أمر الخروج من المايك لـ {len(target_clients)} حسابات.")
    logger.info(f"✅ تم تنفيذ أمر الخروج من المايك لـ {len(target_clients)} حسابات.")
    return {
        "success": True,
        "results": results,
        "count": len(target_clients),
    }


@router.post("/room/send_gift_batch")
async def api_room_send_gift_batch(request: Request) -> Dict[str, Any]:
    """إرسال دفعة هدايا مخصصة من عدة حسابات مع فترات تأخير بشري آمنة."""
    payload = await request.json()
    room_id = str(payload.get("room_id", "")).strip()
    orders = payload.get("orders") or payload.get("items") or payload.get("queue") or []

    if not orders or not isinstance(orders, list):
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "message": "قائمة الطلبات فارغة أو غير صحيحة",
                "total": 0,
                "success_count": 0,
                "fail_count": 0,
                "results": [],
            },
        )

    delay_min = float(payload.get("delay_min", 2.5))
    delay_max = float(payload.get("delay_max", 5.5))
    if delay_min > delay_max:
        delay_min, delay_max = delay_max, delay_min

    results = []
    success_count = 0

    log_event(f"🎁 بدء تنفيذ دفعة هدايا ({len(orders)} طلب) في الغرفة [#{room_id}]...")
    logger.info(
        f"🎁 بدء تنفيذ دفعة هدايا ({len(orders)} طلب) في الغرفة [#{room_id}]..."
    )

    for idx, order in enumerate(orders):
        if not isinstance(order, dict):
            continue
        if idx > 0:
            delay = random.uniform(delay_min, delay_max)
            await asyncio.sleep(delay)

        bot_name = str(order.get("bot", "")).strip()
        goods_id = str(order.get("goods_id", "19123")).strip()
        goods_name = str(order.get("goods_name", "")).strip()
        goods_num = int(order.get("goods_num", 1))
        price = int(order.get("price", 40))
        send_type = int(order.get("send_type", 2))
        target_user_id = str(order.get("target_user_id", "")).strip()
        target_app_id = str(order.get("target_app_id", "")).strip() or AR_APP_ID_PRO
        target_name = str(order.get("target_name", "")).strip()
        receive_uids = order.get("receive_uids", [])
        order_room_id = str(order.get("room_id", "")).strip() or room_id

        try:
            client = (
                await asyncio.to_thread(get_default_sender_client, bot_name)
                if bot_name
                else await asyncio.to_thread(get_default_sender_client)
            )

            # ضمان تسجيل حضور الحساب داخل الغرفة قبل إرسال الهدايا
            if order_room_id and getattr(client, "current_room_id", None) != order_room_id:
                try:
                    await asyncio.to_thread(client.enter_room, order_room_id)
                except Exception:
                    pass

            sender_label = client.nickname or client.name
            target_desc = target_name or target_user_id[:8] or "المستلم"
            if send_type == 1:
                target_desc = "جميع الجالسين على المايك"
            elif send_type == 3:
                target_desc = f"{len(receive_uids)} مقاعد محددة على المايك"

            gift_label = goods_name or f"هدية #{goods_id}"
            log_event(
                f"🎁 إرسال دفعة [{idx + 1}/{len(orders)}]: {gift_label} (×{goods_num}) "
                f"من [{sender_label}] إلى [{target_desc}]..."
            )
            logger.info(
                f"🎁 إرسال دفعة [{idx + 1}/{len(orders)}]: {gift_label} (×{goods_num}) "
                f"من [{sender_label}] إلى [{target_desc}]..."
            )

            resp = await asyncio.to_thread(
                client.send_gift,
                target_user_id=target_user_id,
                goods_id=goods_id,
                goods_num=goods_num,
                price=price,
                target_app_id=target_app_id,
                target_name=target_name,
                room_id=order_room_id,
                send_type=send_type,
                receive_uids=receive_uids,
            )

            if resp.ok():
                success_count += 1
                total_recipients = len(receive_uids) if send_type == 3 and receive_uids else 1
                total_spent = price * goods_num * total_recipients

                order_new_coins = None
                if isinstance(resp.data, dict):
                    for k in ("coinNum", "coins", "balance", "gold"):
                        if k in resp.data and resp.data[k] is not None:
                            try:
                                order_new_coins = int(resp.data[k])
                                update_bot_balance_cache(client.name, coins=order_new_coins)
                                break
                            except (ValueError, TypeError):
                                pass

                if order_new_coins is None:
                    order_new_coins = deduct_bot_coins_cache(client.name, total_spent)

                if order_new_coins is not None:
                    asyncio.create_task(
                        broadcast_event(
                            "balance_update",
                            {"bot": client.name, "coins": order_new_coins},
                        )
                    )

                log_event(f"✅ تم إرسال {gift_label} بنجاح من [{sender_label}] إلى [{target_desc}]")
                results.append({
                    "bot": client.name,
                    "success": True,
                    "goods_id": goods_id,
                    "goods_name": goods_name,
                    "message": f"تم إرسال {gift_label} بنجاح",
                    "code": resp.code,
                    "new_coins": order_new_coins,
                })
            else:
                log_event(f"❌ فشل إرسال الهدية من [{sender_label}]: {resp.message or resp.code}")
                results.append({
                    "bot": client.name,
                    "success": False,
                    "goods_id": goods_id,
                    "goods_name": goods_name,
                    "message": resp.message or f"فشل الإرسال (كود: {resp.code})",
                    "code": resp.code,
                })
        except Exception as e:
            log_event(f"❌ خطأ أثناء إرسال الهدية من [{bot_name}]: {e}")
            results.append({
                "bot": bot_name,
                "success": False,
                "goods_id": goods_id,
                "goods_name": goods_name,
                "message": str(e),
                "code": -1,
            })

    total = len(orders)

    # مزامنة الرصيد النهائي من السيرفر لكل بوت شارك في الدفعة
    affected_bots = {res["bot"] for res in results if res.get("success") and res.get("bot")}
    for b_name in affected_bots:
        try:
            b_client = await asyncio.to_thread(get_default_sender_client, b_name)
            fresh = await asyncio.to_thread(fetch_and_cache_bot_balance, b_client)
            if fresh and fresh.get("success") and fresh.get("coins") is not None:
                asyncio.create_task(
                    broadcast_event(
                        "balance_update",
                        {"bot": b_name, "coins": fresh["coins"]},
                    )
                )
        except Exception:
            pass

    return {
        "success": success_count > 0,
        "total": total,
        "success_count": success_count,
        "fail_count": total - success_count,
        "results": results,
    }


@router.get("/room/gifts")
async def api_room_gifts() -> Dict[str, Any]:
    """جلب قائمة الهدايا المتاحة في المتجر بأسعارها ومعرفاتها الحقيقية."""
    try:
        client = await asyncio.to_thread(get_default_sender_client)
        resp = await asyncio.to_thread(client.query_gifts)
        gifts_out = []
        if resp.ok() and isinstance(resp.data, list):
            for tab in resp.data:
                tab_name = tab.get("tab", "عام")
                for g in tab.get("goods", []):
                    dto = g.get("goodsDto", {})
                    gid = dto.get("id")
                    price = dto.get("price")
                    title = dto.get("title")
                    if gid and price:
                        gifts_out.append({
                            "goods_id": str(gid),
                            "name": str(title or f"هدية #{gid}"),
                            "price": int(price),
                            "tab": str(tab_name),
                            "icon": str(dto.get("url") or ""),
                        })
        # ترتيب تصاعدي حسب السعر
        gifts_out.sort(key=lambda x: x["price"])
        return {"success": True, "gifts": gifts_out}
    except Exception as e:
        logger.error(f"خطأ في جلب قائمة الهدايا: {e}")
        return {"success": False, "message": str(e), "gifts": []}
