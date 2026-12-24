"""
src/api/main.py — تطبيق FastAPI للوحة التحكم اللحظية (Niko Party Control Hub)

يستبدل Flask dashboard.py بدعم WebSocket للنقل اللحظي للأحداث.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.requests import Request
import jinja2

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.api.ws_manager import ws_manager
from src.utils.logger import logger

# ─── استيراد المسارات ──────────────────────────────────────────────────────
from src.api.routes import bots, rooms, chat, register, extractor, process, logs, profile, contacts, moments


def request_shutdown() -> None:
    """إشعار مولدات SSE بأن مرحلة إيقاف الخادم بدأت.

    يسبق هذا الإشعار انتظار Uvicorn للمهام النشطة، لذلك تنتهي اتصالات
    Server-Sent Events المفتوحة قبل بلوغ مهلة الإيقاف السلس.
    """
    shutting_down = getattr(app.state, "shutting_down", None)
    if shutting_down is not None:
        shutting_down.set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """إدارة دورة حياة التطبيق (بدء وإيقاف)."""
    logger.info("🚀 بدء تشغيل لوحة التحكم اللحظية (FastAPI + WebSocket)")
    # حدث الإيقاف — يوقظ مولدات SSE المعلقة لتُغلق اتصالاتها فورًا عند Ctrl+C
    app.state.shutting_down = asyncio.Event()
    yield
    logger.info("🛑 إيقاف لوحة التحكم اللحظية")
    # إيقاف كل مولدات SSE المعلقة (يحرر اتصالات uvicorn المفتوحة)
    request_shutdown()
    # إنهاء العملية الفرعية (المنسق/بوت الحقائب) إن كانت تعمل من هذه اللوحة
    try:
        from src.api.routes.process import shutdown_active_process

        await asyncio.to_thread(shutdown_active_process)
    except Exception as exc:
        logger.warning(f"تعذر إنهاء العملية الفرعية عند الإيقاف: {exc}")


app = FastAPI(
    title="Niko Party Control Hub",
    description="لوحة التحكم المركزية للبوتات وحقائب الحظ — نقل لحظي عبر WebSocket",
    version="2.1.0",
    lifespan=lifespan,
)

# CORS للسماح للواجهة الأمامية بالاتصال
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── الملفات الثابتة والقوالب ───────────────────────────────────────────────
_static_dir = os.path.join(_ROOT, "static")
_template_dir = os.path.join(_ROOT, "templates")

app.mount("/static", StaticFiles(directory=_static_dir), name="static")

# Jinja2 Environment مباشر (تجنب مشكلة تخزين Starlette المؤقت مع القواميس)
_jinja_env = jinja2.Environment(
    loader=jinja2.FileSystemLoader(_template_dir),
    autoescape=jinja2.select_autoescape(["html", "xml"]),
    enable_async=False,
    cache_size=0,  # تعطيل التخزين المؤقت لتجنب خطأ القاموس غير القابل للتجزئة
)


# ─── نقاط النهاية الأساسية ─────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    """الصفحة الرئيسية للوحة التحكم."""
    template = _jinja_env.get_template("index.html")
    html = template.render(request=request, url_for=lambda endpoint, **kw: f"/static/{kw.get('filename', '')}")
    return HTMLResponse(content=html)


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket) -> None:
    """
    نقطة نهاية WebSocket لبث الأحداث اللحظية للوحة التحكم.
    يربط مع RealtimeEventDispatcher لبث أحداث السوكت فورًا.
    """
    await ws_manager.connect(websocket)
    try:
        while True:
            # انتظار رسائل من العميل (مثل ping أو اشتراك في أحداث معينة)
            data = await websocket.receive_text()
            # يمكن معالجة الرسائل الواردة هنا مستقبلاً
            await ws_manager.broadcast({
                "type": "ack",
                "data": {"received": data},
                "timestamp": time.time(),
            })
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)


# ─── تضمين مسارات API ──────────────────────────────────────────────────────
app.include_router(bots.router, prefix="/api")
app.include_router(rooms.router, prefix="/api")
app.include_router(chat.router, prefix="/api/chat")
app.include_router(register.router, prefix="/api")
app.include_router(extractor.router, prefix="/api")
app.include_router(process.router, prefix="/api")
app.include_router(logs.router, prefix="/api")
app.include_router(profile.router, prefix="/api")
app.include_router(contacts.router, prefix="/api")
app.include_router(moments.router, prefix="/api")


# ─── دالة بث الأحداث للاستخدام من موزع الأحداث ─────────────────────────────
async def broadcast_dashboard_event(event_type: str, data: Any) -> None:
    """بث حدث لحظي لجميع متصفحات لوحة التحكم المتصلة (WebSocket + SSE)."""
    await ws_manager.broadcast_event(event_type, data)
    # نشر أيضًا عبر SharedSSE لمشتركي Server-Sent Events (مثل الهاتف)
    try:
        from src.api.routes.logs import _publish_sse  # type: ignore

        await _publish_sse(event_type, data)
    except Exception as exc:  # pragma: no cover - better-auth fallback
        logger.warning(f"تعذر نشر الحدث عبر SSE: {exc}")


# جعل الدالة متاحة للاستيراد من وحدات أخرى
app.broadcast_dashboard_event = broadcast_dashboard_event  # type: ignore[attr-defined]
