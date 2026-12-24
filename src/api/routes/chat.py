"""
src/api/routes/chat.py — نقاط الدردشة والهدايا (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_client import AR_APP_ID_PRO
from niko_chat import (
    DEFAULT_GIFTS,
    fetch_gifts_catalog,
    get_default_sender_client,
    resolve_target_user,
)
from src.api.routes.bots import (
    deduct_bot_coins_cache,
    fetch_and_cache_bot_balance,
    update_bot_balance_cache,
)
from src.api.routes.logs import broadcast_event, log_event
from src.infrastructure.database.repositories import PrivateMessage, private_message_repo
from src.utils.logger import logger

router = APIRouter(tags=["chat"])


@router.get("/gifts")
async def api_chat_gifts() -> Dict[str, Any]:
    """جلب كتالوج الهدايا المتاح في السيرفر."""
    try:
        client = await asyncio.to_thread(get_default_sender_client)
        gifts = await asyncio.to_thread(fetch_gifts_catalog, client)
        return {"success": True, "gifts": gifts}
    except Exception as e:
        logger.error(f"خطأ في جلب كتالوج الهدايا: {e}")
        return {"success": True, "gifts": DEFAULT_GIFTS, "fallback": True, "error": str(e)}


@router.get("/im_token")
async def api_chat_im_token(bot: str = "") -> Dict[str, Any]:
    """جلب توكن RongCloud IM للمستخدم المختار."""
    try:
        client = await asyncio.to_thread(get_default_sender_client, bot or None)
        resp = await asyncio.to_thread(client.get_im_token)
        if not resp.ok():
            logger.warning(f"⚠️ تعذر جلب توكن IM للحساب [{client.name}]: code={resp.code}, msg={resp.message}")
            return JSONResponse(status_code=400, content={"success": False, "message": resp.message or "تعذر جلب توكن الدردشة"})
        if resp.ok() and resp.data:
            im_token_val = resp.data.get("imToken") if isinstance(resp.data, dict) else str(resp.data)
            return {
                "success": True,
                "imToken": im_token_val,
                "appKey": "8brlm7uf8yil3",
                "userId": client.user_id,
                "bot": client.name,
                "nickname": client.nickname or client.name,
            }
        else:
            return JSONResponse(status_code=400, content={"success": False, "message": resp.message or "تعذر جلب توكن الدردشة"})
    except Exception as e:
        logger.error(f"خطأ في جلب توكن IM: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/search_user")
async def api_chat_search_user(request: Request) -> Dict[str, Any]:
    """البحث عن حساب بالرقم واستخراج بياناته الكاملة."""
    payload = await request.json()
    display_id = str(payload.get("display_id") or payload.get("query") or payload.get("uid") or "").strip()
    bot_name = str(payload.get("bot", "")).strip() or None

    if not display_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى كتابة رقم الحساب المستهدف"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔍 البحث عن الحساب [{display_id}] بواسطة [{client.name}]...")
        logger.info(f"🔍 البحث عن الحساب [{display_id}] بواسطة [{client.name}]...")
        user = await asyncio.to_thread(resolve_target_user, client, display_id)
        if not user or not user.get("userId"):
            log_event(f"❌ لم يتم العثور على الحساب برقم [{display_id}]")
            logger.warning(f"❌ لم يتم العثور على الحساب برقم [{display_id}]")
            return JSONResponse(status_code=404, content={"success": False, "message": f"لم يتم العثور على أي حساب مسجل برقم: {display_id}"})

        room_str = f" [متواجد في الغرفة: #{user['roomId']}]" if user.get("roomId") else ""
        log_event(f"✅ تم العثور على الحساب: {user['nickname']} (UID: {user['displayId']}){room_str}")
        logger.info(f"✅ تم العثور على الحساب: {user['nickname']} (UID: {user['displayId']}){room_str}")
        return {"success": True, "user": user}
    except Exception as e:
        log_event(f"خطأ أثناء البحث عن الحساب: {e}")
        logger.error(f"خطأ أثناء البحث عن الحساب: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/follow")
async def api_chat_follow(request: Request) -> Dict[str, Any]:
    """متابعة أو إلغاء متابعة حساب مستهدف."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip() or None
    target_user_id = str(payload.get("target_user_id", "")).strip()
    target_app_id = str(payload.get("target_app_id", "")).strip() or AR_APP_ID_PRO
    raw_action = payload.get("action")
    if raw_action is None and "follow" in payload:
        follow_val = payload["follow"]
        if isinstance(follow_val, bool):
            raw_action = "follow" if follow_val else "unfollow"
        else:
            raw_action = str(follow_val)
    action = str(raw_action or "follow").lower().strip()
    target_name = str(payload.get("target_name", "")).strip() or "المستخدم"

    if not target_user_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "معرّف المستخدم غير متوفر"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        sender_name = client.nickname or client.name

        if action == "unfollow":
            resp = await asyncio.to_thread(client.unfollow_user, target_app_id, target_user_id)
            if resp.ok():
                log_event(f"قام الحساب [{sender_name}] بإلغاء متابعة [{target_name}].")
                logger.info(f"قام الحساب [{sender_name}] بإلغاء متابعة [{target_name}].")
                return {"success": True, "isFollowed": False, "message": f"تم إلغاء متابعة {target_name}"}
            else:
                return JSONResponse(status_code=400, content={"success": False, "message": resp.message or "تعذر إلغاء المتابعة"})
        else:
            resp = await asyncio.to_thread(client.follow_user, target_app_id, target_user_id)
            if resp.ok():
                log_event(f"قام الحساب [{sender_name}] بمتابعة [{target_name}] بنجاح.")
                logger.info(f"قام الحساب [{sender_name}] بمتابعة [{target_name}] بنجاح.")
                return {"success": True, "isFollowed": True, "message": f"تمت متابعة {target_name} بنجاح"}
            else:
                return JSONResponse(status_code=400, content={"success": False, "message": resp.message or "تعذر إتمام المتابعة"})
    except Exception as e:
        log_event(f"خطأ أثناء تعديل حالة المتابعة: {e}")
        logger.error(f"خطأ أثناء تعديل حالة المتابعة: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/send_msg")
async def api_chat_send_msg(request: Request) -> Dict[str, Any]:
    """إرسال رسالة دردشة خاصة إلى حساب معين."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip() or None
    content = str(payload.get("content", "")).strip()
    target_user_id = str(payload.get("target_user_id", "")).strip()
    target_app_id = str(payload.get("target_app_id", "")).strip() or AR_APP_ID_PRO
    target_uid = str(payload.get("target_uid", "")).strip()
    room_id = str(payload.get("room_id", "")).strip()

    if not content:
        return JSONResponse(status_code=400, content={"success": False, "message": "نص الرسالة فارغ"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)

        if not target_user_id and target_uid:
            user = await asyncio.to_thread(resolve_target_user, client, target_uid)
            if user:
                target_user_id = user.get("userId", "")
                target_app_id = user.get("appId", AR_APP_ID_PRO)
                if not room_id and user.get("roomId"):
                    room_id = str(user.get("roomId"))

        if not target_user_id:
            return JSONResponse(status_code=400, content={"success": False, "message": "معرّف المستخدم المستهدف غير متوفر"})

        target_desc = target_uid or target_user_id[:8]
        if room_id:
            log_event(f"💬 إرسال رسالة من [{client.name}] إلى الغرفة [#{room_id}] للشخص [{target_desc}]: {content[:30]}...")
            logger.info(f"💬 إرسال رسالة من [{client.name}] إلى الغرفة [#{room_id}] للشخص [{target_desc}]: {content[:30]}...")
        else:
            log_event(f"💬 إرسال رسالة من [{client.name}] إلى [{target_desc}]: {content[:30]}...")
            logger.info(f"💬 إرسال رسالة من [{client.name}] إلى [{target_desc}]: {content[:30]}...")

        resp = await asyncio.to_thread(
            client.send_chat_message,
            target_user_id=target_user_id,
            content=content,
            target_app_id=target_app_id,
            room_id=room_id,
        )

        if resp.ok():
            log_event("✅ تم تسليم الرسالة بنجاح إلى المستلم.")
            logger.info("✅ تم تسليم الرسالة بنجاح إلى المستلم.")

            # ── حفظ الرسالة الصادرة في صندوق الوارد (Inbox) ────────────────────
            try:
                _save_outgoing_message(
                    bot_name=client.name,
                    target_uid=target_uid or target_user_id,
                    target_user_id=target_user_id,
                    target_nick=payload.get("target_nick", "") or "",
                    target_avatar=payload.get("target_avatar", "") or "",
                    content=content,
                )
            except Exception as _e:
                logger.warning(f"⚠️ تعذر حفظ الرسالة في الـ inbox: {_e}")

            return {"success": True, "message": "تم إرسال الرسالة بنجاح", "code": resp.code}
        else:
            err_msg = resp.message or f"فشل الطلب من السيرفر (كود: {resp.code})"
            log_event(f"❌ فشل إرسال الرسالة: {err_msg}")
            logger.warning(f"❌ فشل إرسال الرسالة: {err_msg}")
            return JSONResponse(status_code=400, content={"success": False, "message": err_msg, "code": resp.code})
    except Exception as e:
        log_event(f"خطأ أثناء إرسال الرسالة: {e}")
        logger.error(f"خطأ أثناء إرسال الرسالة: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/send_greet")
async def api_chat_send_greet(request: Request) -> Dict[str, Any]:
    """إلقاء التحية ومراسلة الحساب (Say Hi) — تم إلغاء الميزة."""
    return JSONResponse(
        status_code=400,
        content={"success": False, "message": "تم إلغاء ميزة إلقاء التحية من النظام"}
    )


@router.post("/send_gift")
async def api_chat_send_gift(request: Request) -> Dict[str, Any]:
    """إرسال هدية إلى الحساب المستهدف."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip() or None
    target_user_id = str(payload.get("target_user_id", "")).strip()
    target_app_id = str(payload.get("target_app_id", "")).strip() or AR_APP_ID_PRO
    target_uid = str(payload.get("target_uid", "")).strip()
    target_name = str(payload.get("target_name", "")).strip()
    goods_id = str(payload.get("goods_id", "1")).strip()
    goods_name = str(payload.get("goods_name", "")).strip()
    goods_num = int(payload.get("goods_num", 1))
    price = int(payload.get("price", 10))
    room_id = str(payload.get("room_id", "")).strip()
    send_type = int(payload.get("send_type", 2))
    receive_uids = payload.get("receive_uids", [])

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)

        if send_type == 1:
            target_desc = "جميع الجالسين على المايك"
        elif send_type == 3:
            target_desc = f"{len(receive_uids)} مقاعد محددة على المايك"
        else:
            if not target_user_id and target_uid:
                user = await asyncio.to_thread(resolve_target_user, client, target_uid)
                if user:
                    target_user_id = user.get("userId", "")
                    target_app_id = user.get("appId", AR_APP_ID_PRO)
                    if not target_name:
                        target_name = user.get("nickname", "")
                    if not room_id and user.get("roomId"):
                        room_id = str(user.get("roomId"))

            if not target_user_id and not receive_uids:
                return JSONResponse(status_code=400, content={"success": False, "message": "معرّف المستخدم المستهدف غير متوفر"})
            target_desc = target_name or target_uid or target_user_id[:8]

        gift_label = goods_name or f"هدية #{goods_id}"
        room_desc = f" في الغرفة [#{room_id}]" if room_id else ""
        log_event(f"🎁 إرسال {gift_label} (×{goods_num}){room_desc} من [{client.name}] إلى [{target_desc}]...")
        logger.info(f"🎁 إرسال {gift_label} (×{goods_num}){room_desc} من [{client.name}] إلى [{target_desc}]...")
        resp = await asyncio.to_thread(
            client.send_gift,
            target_user_id=target_user_id,
            goods_id=goods_id,
            goods_num=goods_num,
            price=price,
            target_app_id=target_app_id,
            target_name=target_name,
            room_id=room_id,
            send_type=send_type,
            receive_uids=receive_uids,
        )

        if resp.ok():
            log_event(f"🎉 تم إرسال {gift_label} بنجاح إلى [{target_desc}]!")
            logger.info(f"🎉 تم إرسال {gift_label} بنجاح إلى [{target_desc}]!")

            # ─── تحديث الرصيد بعد إرسال الهدية (Issue #52) ───
            total_recipients = len(receive_uids) if send_type == 3 and receive_uids else 1
            total_spent = price * goods_num * max(1, total_recipients)
            new_coins = None

            # 1. التحقق إن كانت استجابة السيرفر تحوي الرصيد الجديد مباشرة
            if isinstance(resp.data, dict):
                for k in ("coinNum", "coins", "balance", "gold"):
                    if k in resp.data and resp.data[k] is not None:
                        try:
                            new_coins = int(resp.data[k])
                            update_bot_balance_cache(client.name, coins=new_coins)
                            break
                        except (ValueError, TypeError):
                            pass

            # 2. جلب الرصيد الحقيقي المحدث من خادم Niko
            if new_coins is None:
                fresh = await asyncio.to_thread(fetch_and_cache_bot_balance, client)
                if fresh and fresh.get("success"):
                    new_coins = fresh.get("coins")

            # 3. في حال تعذر الاستعلام، خصم المبلغ من الكاش الداخلي كإجراء احتياطي
            if new_coins is None:
                new_coins = deduct_bot_coins_cache(client.name, total_spent)

            # 4. بث حدث تحديث الرصيد لحظياً للمتصلين عبر WebSocket و SSE
            if new_coins is not None:
                asyncio.create_task(
                    broadcast_event("balance_update", {"bot": client.name, "coins": new_coins})
                )

            # 5. حفظ الهدية في سجل المحادثة كحدث هدية مرئي
            if (target_uid or target_user_id) and send_type == 2:
                try:
                    _save_outgoing_message(
                        bot_name=client.name,
                        target_uid=target_uid or target_user_id,
                        target_user_id=target_user_id,
                        target_nick=target_name or "",
                        content=f"هدية {gift_label} × {goods_num}",
                        msg_type="gift",
                    )
                except Exception as _e:
                    logger.warning(f"⚠️ تعذر حفظ الهدية في سجل المحادثة: {_e}")

            return {
                "success": True,
                "message": f"تم إرسال {gift_label} بنجاح!",
                "code": resp.code,
                "new_coins": new_coins,
                "bot": client.name,
                "total_spent": total_spent,
            }
        else:
            err_msg = resp.message or f"فشل إرسال الهدية (كود: {resp.code})"
            log_event(f"❌ فشل إرسال الهدية: {err_msg}")
            logger.warning(f"❌ فشل إرسال الهدية: {err_msg}")
            return JSONResponse(status_code=400, content={"success": False, "message": err_msg, "code": resp.code})
    except Exception as e:
        log_event(f"خطأ أثناء إرسال الهدية: {e}")
        logger.error(f"خطأ أثناء إرسال الهدية: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ════════════════════════════════════════════════════════════════════════════════
# دوال مساعدة لصندوق الوارد (Inbox Helpers)
# ════════════════════════════════════════════════════════════════════════════════


def _save_outgoing_message(
    *,
    bot_name: str,
    target_uid: str,
    target_user_id: str = "",
    target_nick: str = "",
    target_avatar: str = "",
    target_sex: int = 1,
    content: str,
    msg_type: str = "text",
) -> None:
    """حفظ رسالة صادرة (من البوت إلى المستخدم) في جدول private_messages."""
    if not target_uid or not content:
        return
    msg = PrivateMessage(
        bot_name=bot_name,
        direction="out",
        target_uid=str(target_uid),
        target_user_id=target_user_id or None,
        target_nick=target_nick,
        target_avatar=target_avatar,
        target_sex=target_sex,
        content=content,
        msg_type=msg_type,
        is_read=True,  # الصادرة تُعتبر مقروءة دائماً
    )
    private_message_repo.save(msg)


def _save_incoming_message(
    *,
    bot_name: str,
    target_uid: str,
    target_user_id: str = "",
    target_nick: str = "",
    target_avatar: str = "",
    target_sex: int = 1,
    content: str,
    msg_type: str = "text",
) -> None:
    """حفظ رسالة واردة (من المستخدم إلى البوت) في جدول private_messages."""
    if not target_uid or not content:
        return
    msg = PrivateMessage(
        bot_name=bot_name,
        direction="in",
        target_uid=str(target_uid),
        target_user_id=target_user_id or None,
        target_nick=target_nick,
        target_avatar=target_avatar,
        target_sex=target_sex,
        content=content,
        msg_type=msg_type,
        is_read=False,
    )
    private_message_repo.save(msg)


# ════════════════════════════════════════════════════════════════════════════════
# نقاط صندوق الوارد (Inbox API Endpoints)
# ════════════════════════════════════════════════════════════════════════════════


@router.get("/inbox/conversations")
async def api_inbox_conversations(bot: str = "") -> Dict[str, Any]:
    """
    جلب قائمة المحادثات.
    - إذا حُدد bot: محادثات ذلك البوت فقط.
    - إذا لم يُحدد: كل المحادثات لجميع البوتات.
    """
    try:
        if bot:
            conversations = await asyncio.to_thread(
                private_message_repo.get_conversations, bot
            )
        else:
            conversations = await asyncio.to_thread(
                private_message_repo.get_all_conversations
            )
        total_unread = await asyncio.to_thread(
            private_message_repo.get_unread_count, bot or None
        )
        return {
            "success": True,
            "conversations": conversations,
            "total_unread": total_unread,
        }
    except Exception as e:
        logger.error(f"خطأ في جلب قائمة المحادثات: {e}")
        return JSONResponse(
            status_code=500, content={"success": False, "message": str(e)}
        )


@router.get("/inbox/messages")
async def api_inbox_messages(
    bot: str, uid: str, limit: int = 50, before_id: int = 0
) -> Dict[str, Any]:
    """
    جلب رسائل محادثة واحدة.
    - bot: اسم البوت
    - uid: الـ displayId أو UID للمستخدم الآخر
    - limit: عدد الرسائل (افتراضي 50)
    - before_id: للتحميل التدريجي (رسائل أقدم من id معين)
    """
    if not bot or not uid:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "bot و uid مطلوبان"},
        )
    try:
        messages = await asyncio.to_thread(
            private_message_repo.get_messages,
            bot,
            uid,
            limit,
            before_id if before_id > 0 else None,
        )
        return {
            "success": True,
            "messages": [m.to_dict() for m in messages],
            "count": len(messages),
        }
    except Exception as e:
        logger.error(f"خطأ في جلب الرسائل: {e}")
        return JSONResponse(
            status_code=500, content={"success": False, "message": str(e)}
        )


@router.post("/inbox/mark_read")
async def api_inbox_mark_read(request: Request) -> Dict[str, Any]:
    """تعليم جميع رسائل محادثة كمقروءة."""
    payload = await request.json()
    bot = str(payload.get("bot", "")).strip()
    uid = str(payload.get("uid", "")).strip()
    if not bot or not uid:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "bot و uid مطلوبان"},
        )
    try:
        updated = await asyncio.to_thread(private_message_repo.mark_read, bot, uid)
        return {"success": True, "updated": updated}
    except Exception as e:
        logger.error(f"خطأ في تعليم الرسائل كمقروءة: {e}")
        return JSONResponse(
            status_code=500, content={"success": False, "message": str(e)}
        )


@router.post("/inbox/receive")
async def api_inbox_receive(request: Request) -> Dict[str, Any]:
    """
    استقبال رسالة واردة أو صادرة وحفظها في الـ Inbox.
    يُستدعى من:
    1. خطاف RongCloud IM (إذا ضُبط webhook)
    2. الواجهة الأمامية عند استقبال رسالة عبر RongCloud SDK
    3. الواجهة الأمامية عند إرسال رسالة مباشرة عبر RongCloud SDK
    """
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip()
    direction = str(payload.get("direction", "in")).strip().lower()
    target_uid = str(payload.get("from_uid", "") or payload.get("target_uid", "")).strip()
    target_user_id = str(payload.get("from_user_id", "") or payload.get("target_user_id", "")).strip()
    target_nick = str(payload.get("from_nick", "") or payload.get("target_nick", "")).strip()
    target_avatar = str(payload.get("from_avatar", "") or payload.get("target_avatar", "")).strip()
    content = str(payload.get("content", "")).strip()
    msg_type = str(payload.get("msg_type", "text")).strip()
    target_sex_raw = payload.get("from_sex", payload.get("target_sex", 1))
    target_sex = int(target_sex_raw) if target_sex_raw is not None else 1

    if not bot_name or not target_uid or not content:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "bot و from_uid و content مطلوبة"},
        )

    try:
        if direction == "out":
            await asyncio.to_thread(
                _save_outgoing_message,
                bot_name=bot_name,
                target_uid=target_uid,
                target_user_id=target_user_id,
                target_nick=target_nick,
                target_avatar=target_avatar,
                target_sex=target_sex,
                content=content,
                msg_type=msg_type,
            )
            return {"success": True}

        await asyncio.to_thread(
            _save_incoming_message,
            bot_name=bot_name,
            target_uid=target_uid,
            target_user_id=target_user_id,
            target_nick=target_nick,
            target_avatar=target_avatar,
            target_sex=target_sex,
            content=content,
            msg_type=msg_type,
        )
        # بث حدث WebSocket للواجهة
        asyncio.create_task(
            broadcast_event("new_private_message", {
                "bot": bot_name,
                "from_uid": target_uid,
                "from_nick": target_nick,
                "from_avatar": target_avatar,
                "content": content,
                "msg_type": msg_type,
            })
        )
        logger.info(f"📨 رسالة واردة من [{target_nick or target_uid}] إلى البوت [{bot_name}]: {content[:30]}...")
        return {"success": True}
    except Exception as e:
        logger.error(f"خطأ في استقبال الرسالة: {e}")
        return JSONResponse(
            status_code=500, content={"success": False, "message": str(e)}
        )


@router.post("/presence")
async def api_chat_presence(request: Request) -> Dict[str, Any]:
    """تحديث حالة الاتصال (Online/Offline) للبوت في خوادم Niko Party."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip() or None
    online_state = int(payload.get("online", 2))
    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        resp = await asyncio.to_thread(
            client.call,
            "vivalive-anchor",
            "v.a.anchorNotifyOnOrOffLine",
            "anchorNotifyOnOrOffLine",
            {"online": online_state},
        )
        return {"success": resp.ok(), "code": resp.code, "message": resp.message}
    except Exception as e:
        logger.warning(f"تعذر إرسال حالة الاتصال للبوت {bot_name}: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})
