"""
src/api/routes/logs.py — نقاط السجلات الحية ومركز بث الأحداث (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import AsyncIterator
from typing import Any, Dict, List

from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from src.utils.logger import logger

router = APIRouter(tags=["logs"])

_log_buffer: deque = deque(maxlen=300)

# مشتركي SSE لبث الأحداث اللحظية (لوحة التحكم والهاتف)
_sse_subscribers: List[asyncio.Queue] = []

# أنواع أحداث السوكت القادمة من جسر المنسق (M2.4) التي تُعرض في مراقب الغرف
_SOCKET_EVENT_KINDS = {
    "pocket_add",
    "pocket_start",
    "pocket_end",
    "rain_result",
    "gift_broadcast",
}


def log_event(text: str) -> None:
    """إضافة سطر إلى سجلات النظام الحية."""
    ts = time.strftime("%H:%M:%S")
    entry = f"[{ts}] {text}"
    _log_buffer.append(entry)


def _format_socket_event(kind: str, data: Dict[str, Any]) -> str:
    """تنسيق رسالة عربية مقروءة لحدث سوكت قادم من الجسر."""
    room = str(data.get("roomId", "") or "")
    if kind == "pocket_add":
        gold = data.get("gold") or data.get("amount") or 0
        remain = data.get("remainTime") or data.get("openIn") or 0
        is_rain = bool(data.get("isRain", False))
        return (
            f"⚡ رصد صندوق جديد في الغرفة #{room}: كوينز={gold} | "
            f"عداد={remain}s | مطر={'نعم' if is_rain else 'لا'}"
        )
    if kind == "pocket_start":
        remain = data.get("remainTime", 0)
        return f"⏱️ انطلاق العد التنازلي للصندوق في الغرفة #{room} (متبقي {remain}s)"
    if kind == "pocket_end":
        return f"🏁 انتهى صندوق الحظ ونفذ رصيده في الغرفة #{room}"
    if kind == "rain_result":
        winners = data.get("userList") or []
        return (
            f"🌧️ اختتام مطر الكوينز في الغرفة #{room}: "
            f"إجمالي={data.get('totalGold', 0)} | فائزون={len(winners)}"
        )
    if kind == "gift_broadcast":
        gift = data.get("goodsName") or data.get("giftName") or "هدية"
        sender = data.get("senderNickName") or data.get("senderName") or ""
        return f"🎁 بث هدية [{gift}] في الغرفة #{room} من [{sender}]".rstrip()
    return str(data)[:120]


async def broadcast_event(event_type: str, data: Any) -> None:
    """بث حدث عبر WebSocket و SSE معًا (نقطة الدخول الموحدة للوحة)."""
    from src.api.main import ws_manager

    await ws_manager.broadcast_event(event_type, data)
    await _publish_sse(event_type, data)


def publish_room_event(kind: str, message: str, data: Dict[str, Any] | None = None) -> None:
    """نشر حدث غرفة (room_event) بشكل fire-and-forget — آمن من سياقات async فقط."""
    payload = {
        "type": kind,
        "time": time.strftime("%H:%M:%S"),
        "message": message,
    }
    if data:
        payload.update(data)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # لا يوجد حلقة أحداث (خيط عامل) — يكتفي بالتخزين المؤقت إن وجد
    loop.create_task(broadcast_event("room_event", payload))


async def _publish_sse(event_type: str, data: Any) -> None:
    """نشر حدث لجميع مشتركي SSE المتصلين."""
    if not _sse_subscribers:
        return
    payload = {
        "type": event_type,
        "data": data,
        "timestamp": time.time(),
    }
    dead: List[asyncio.Queue] = []
    for q in list(_sse_subscribers):
        try:
            q.put_nowait(payload)
        except Exception:
            dead.append(q)
    for q in dead:
        if q in _sse_subscribers:
            _sse_subscribers.remove(q)


@router.get("/logs")
async def api_logs() -> Dict[str, Any]:
    """جلب سجلات الأحداث الحية."""
    from src.api.routes.process import get_process_status

    process_status = get_process_status()
    return {
        "success": True,
        "logs": list(_log_buffer),
        "is_running": process_status["running"],
        "process_type": process_status["type"],
    }


@router.post("/events/publish")
async def api_publish_event(request: Request) -> Dict[str, Any]:
    """نقطة نهاية لنشر أحداث إلى لوحة التحكم عبر WebSocket و SSE."""
    body = await request.json()
    event_type = str(body.get("type", "general"))
    data = body.get("data", {})
    # بث عبر WebSocket
    asyncio.create_task(broadcast_event(event_type, data))
    # أحداث السوكت من الجسر (M2.4) تُحوَّل أيضًا إلى room_event لمراقب الغرف في الواجهة
    if event_type in _SOCKET_EVENT_KINDS:
        message = _format_socket_event(event_type, data if isinstance(data, dict) else {})
        # fire-and-forget: تنشر داخليًا عبر loop.create_task
        publish_room_event(event_type, message)
        log_event(message)
    logger.info(f"نشر حدث لوحة التحكم: {event_type}")
    return {"success": True}


@router.get("/events/stream", response_class=EventSourceResponse)
async def api_events_stream(request: Request) -> AsyncIterator[ServerSentEvent]:
    """بث أحداث اللحظية عبر Server-Sent Events للوحة التحكم والهاتف."""
    queue: asyncio.Queue = asyncio.Queue()
    _sse_subscribers.append(queue)
    # حدث الإيقاف من دورة حياة التطبيق — لإنهاء البث فورًا عند Ctrl+C بدل انتظار المهلة
    shutting_down: asyncio.Event = getattr(request.app.state, "shutting_down", None) or asyncio.Event()
    queue_task: asyncio.Task | None = None
    shutdown_task: asyncio.Task | None = None
    try:
        # handshake متوافق مع تدفق Flask السابق؛ يتجاهل العميل هذا الحدث
        # ولا يبدأ معالجةroom/phone events إلا بعد وصول payload فعلي.
        yield ServerSentEvent(data={"type": "connected", "data": {}})
        while True:
            if await request.is_disconnected():
                break
            queue_task = asyncio.ensure_future(queue.get())
            shutdown_task = asyncio.ensure_future(shutting_down.wait())
            done, _pending = await asyncio.wait(
                {queue_task, shutdown_task},
                timeout=30.0,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if shutdown_task in done and shutting_down.is_set():
                break
            if queue_task in done:
                event = queue_task.result()
                # الإرسال عبر data: فقط (بدون event:) ليصل إلى es.onmessage في الواجهة،
                # و data يُرمَّز JSON تلقائيًا من FastAPI — نمرر القاموس مباشرة.
                yield ServerSentEvent(data=event)
            elif not done:
                # إبقاء الاتصال حياً
                yield ServerSentEvent(comment="ping")
    finally:
        # تنظيف المهام المعلقة لتجنب تسريبها في الحلقة
        for t in (queue_task, shutdown_task):
            if t is not None and not t.done():
                t.cancel()
        if queue in _sse_subscribers:
            _sse_subscribers.remove(queue)
