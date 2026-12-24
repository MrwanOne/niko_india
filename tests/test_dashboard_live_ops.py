"""
tests/test_dashboard_live_ops.py — اختبارات عمليات التشغيل الحي للوحة التحكم.

يغطي:
1. تحويل أنواع أحداث الجسر (pocket_add/rain_result/...) إلى room_event لمراقب الغرف
   عبر POST /api/events/publish، مع تغذية السجلات الحية (/api/logs).
2. ظهور أسطر log_event عبر GET /api/logs.
3. بث seat_update عند جلب مقاعد الغرفة (GET /api/room/seats).
4. ضبط app.state.shutting_down في دورة حياة التطبيق (يوقظ مولدات SSE عند الإيقاف).
5. إنهاء العملية الفرعية عند الإغلاق (shutdown_active_process).
6. تغذية مخرجات المنسق الفرعية إلى السجلات الحية (reader_thread).

التصميم يتبع نمط tests/test_sse_stream.py: خيط خلفي يطلق الطلبات دوريًا لتفادي
سباق تسجيل المشترك، وخيط قارئ يغذي طابورًا، ومهلة صارمة (deadline) في الخيط الرئيسي.
"""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

# المهلة الصارمة لانتظار وصول الحدث عبر تدفق SSE
_STREAM_DEADLINE_SECONDS = 10.0
# الفاصل بين محاولات الطلب من الخيط الخلفي (لتجاوز سباق تسجيل المشترك)
_REQUEST_INTERVAL_SECONDS = 0.5


def _reader(response: Any, lines_queue: "queue.Queue[Optional[str]]") -> None:
    """خيط قارئ يستهلك أسطر تدفق SSE ويغذيها إلى طابور للخيط الرئيسي."""
    try:
        for line in response.iter_lines():
            lines_queue.put(line)
    except Exception:  # noqa: BLE001 — يُتوقع استثناء عند إغلاق التدفق
        pass
    finally:
        lines_queue.put(None)


def _collect_data_payloads(
    lines_queue: "queue.Queue[Optional[str]]",
    deadline: float,
    want: int = 1,
) -> List[Dict[str, Any]]:
    """قراءة أسطر SSE حتى جمع العدد المطلوب من حمولات data: ضمن المهلة."""
    payloads: List[Dict[str, Any]] = []
    while time.monotonic() < deadline and len(payloads) < want:
        remaining = max(0.0, deadline - time.monotonic())
        try:
            line = lines_queue.get(timeout=remaining)
        except queue.Empty:
            break
        if line is None:
            break
        if line.startswith("data:"):
            try:
                payload = json.loads(line[len("data:"):].strip())
            except (ValueError, json.JSONDecodeError):
                continue
            # handshake متوافق مع Flask السابق؛ لا يمثل حدث غرفة فعلياً.
            if payload.get("type") == "connected":
                continue
            payloads.append(payload)
    return payloads


# ─── 1) تحويل أحداث الجسر إلى room_event ───────────────────────────────────

def test_publish_bridge_kind_generates_room_event_and_log() -> None:
    """نشر pocket_add عبر publish يولّد room_event بسطر سجل عربي مرئي في /api/logs."""
    stop_event = threading.Event()
    lines_queue: "queue.Queue[Optional[str]]" = queue.Queue()
    publish_errors: List[str] = []

    def publisher(test_client: TestClient) -> None:
        time.sleep(0.3)
        while not stop_event.is_set():
            try:
                r = test_client.post(
                    "/api/events/publish",
                    json={"type": "pocket_add", "data": {"roomId": "777", "gold": 500}},
                )
                if r.status_code != 200:
                    publish_errors.append(f"publish status {r.status_code}")
            except Exception as exc:  # noqa: BLE001
                publish_errors.append(f"publish exception: {exc}")
            time.sleep(_REQUEST_INTERVAL_SECONDS)

    test_client = TestClient(app)
    threads: List[threading.Thread] = []
    with test_client:
        stream_cm = test_client.stream("GET", "/api/events/stream")
        try:
            with stream_cm as resp:
                assert resp.status_code == 200
                pub = threading.Thread(target=publisher, args=(test_client,), daemon=True)
                rdr = threading.Thread(target=_reader, args=(resp, lines_queue), daemon=True)
                pub.start()
                rdr.start()
                threads = [pub, rdr]

                payloads = _collect_data_payloads(
                    lines_queue, time.monotonic() + _STREAM_DEADLINE_SECONDS, want=2
                )
                types = {p.get("type") for p in payloads}
                assert "room_event" in types, (
                    f"لم يُنتج نشر pocket_add حدث room_event. الأنواع الواردة: {types}. "
                    f"أخطاء النشر: {publish_errors or 'لا يوجد'}"
                )
                room_evt = next(p for p in payloads if p.get("type") == "room_event")
                data = room_evt.get("data") or {}
                assert data.get("type") == "pocket_add"
                assert data.get("time"), f"حدث room_event بلا وقت: {room_evt}"
                assert "رصد صندوق جديد" in data.get("message", ""), (
                    f"رسالة room_event غير منسقة عربيًا: {data.get('message')}"
                )
        finally:
            stop_event.set()
            for t in threads:
                if t.is_alive():
                    t.join(timeout=2.0)

    # سطر السجل العربي وصل إلى السجلات الحية
    r = test_client.get("/api/logs")
    assert r.status_code == 200
    assert any("رصد صندوق جديد" in ln for ln in r.json().get("logs", []))


# ─── 2) السجلات الحية ──────────────────────────────────────────────────────

def test_log_event_visible_via_api_logs() -> None:
    """سطر log_event يظهر في استجابة /api/logs مع طابع زمني."""
    from src.api.routes.logs import log_event

    marker = f"سطر اختبار فريد {time.time()}"
    log_event(marker)
    r = TestClient(app).get("/api/logs")
    assert r.status_code == 200
    logs = r.json().get("logs", [])
    assert any(marker in ln for ln in logs), f"لم يظهر السطر في /api/logs: {logs[-3:]}"


# ─── 3) بث seat_update عند جلب المقاعد ─────────────────────────────────────

def test_room_seats_publishes_seat_update() -> None:
    """جلب مقاعد الغرفة يبث حدث seat_update عبر SSE بحمولة المقاعد."""
    from src.api.routes import rooms as rooms_module

    # عميل وهمي: query_room_seats يعيد مقعدًا مشغولًا واحدًا
    seat_resp = MagicMock()
    seat_resp.ok.return_value = True
    seat_resp.data = [
        {"orderNo": 3, "status": 1, "userId": "u1", "userName": "User3", "uid": 42}
    ]
    mock_client = MagicMock()
    mock_client.query_room_seats.return_value = seat_resp
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"

    stop_event = threading.Event()
    lines_queue: "queue.Queue[Optional[str]]" = queue.Queue()

    def seat_fetcher(test_client: TestClient) -> None:
        time.sleep(0.5)
        while not stop_event.is_set():
            try:
                test_client.get("/api/room/seats", params={"room_id": "777"})
            except Exception:  # noqa: BLE001 — قد يفشل أثناء إغلاق التدفق
                pass
            time.sleep(_REQUEST_INTERVAL_SECONDS)

    test_client = TestClient(app)
    threads: List[threading.Thread] = []
    with test_client:
        stream_cm = test_client.stream("GET", "/api/events/stream")
        try:
            with stream_cm as resp:
                assert resp.status_code == 200
                with patch(
                    "src.api.routes.rooms.get_default_sender_client",
                    return_value=mock_client,
                ):
                    fetcher = threading.Thread(
                        target=seat_fetcher, args=(test_client,), daemon=True
                    )
                    rdr = threading.Thread(
                        target=_reader, args=(resp, lines_queue), daemon=True
                    )
                    fetcher.start()
                    rdr.start()
                    threads = [fetcher, rdr]

                    payloads = _collect_data_payloads(
                        lines_queue, time.monotonic() + _STREAM_DEADLINE_SECONDS
                    )
                seat_evt = next(
                    (p for p in payloads if p.get("type") == "seat_update"), None
                )
                assert seat_evt is not None, (
                    f"لم يصل seat_update بعد جلب المقاعد. الأنواع: "
                    f"{[p.get('type') for p in payloads]}"
                )
                data = seat_evt.get("data") or {}
                assert data.get("room_id") == "777"
                assert data.get("seats") and data["seats"][0]["orderNo"] == 3
        finally:
            stop_event.set()
            for t in threads:
                if t.is_alive():
                    t.join(timeout=2.0)


# ─── 4) دورة حياة الإيقاف ──────────────────────────────────────────────────

def test_lifespan_sets_shutting_down_flag() -> None:
    """دورة الحياة تُهيئ حدث shutting_down عند البدء وتضبطه عند الإيقاف."""
    test_client = TestClient(app)
    with test_client:
        assert not app.state.shutting_down.is_set()
    # بعد الخروج من السياق (إيقاف التطبيق) يجب أن يكون الحدث مضبوطًا
    assert app.state.shutting_down.is_set()


# ─── 5) إنهاء العملية الفرعية عند إغلاق اللوحة ─────────────────────────────

def test_shutdown_active_process_terminates_child() -> None:
    """shutdown_active_process ينهي المنسق الفرعي ويعيد الحالة العامة للصفر."""
    from src.api.routes import process as process_module

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    original_proc = process_module._active_process
    original_type = process_module._active_proc_type
    process_module._active_process = proc
    process_module._active_proc_type = "اختبار الإيقاف"
    try:
        process_module.shutdown_active_process()
        assert proc.poll() is not None, "العملية الفرعية لم تُنهَ بعد shutdown_active_process"
        assert process_module._active_process is None
        assert process_module._active_proc_type is None
    finally:
        if proc.poll() is None:  # أمان التنظيف
            proc.kill()
            proc.wait(timeout=5)
        process_module._active_process = original_proc
        process_module._active_proc_type = original_type


# ─── 6) مخرجات المنسق تصل إلى السجلات الحية ────────────────────────────────

def test_reader_thread_feeds_live_logs() -> None:
    """تشغيل المنسق من اللوحة يغذي أسطر مخرجاته إلى سجل /api/logs الحي."""
    from src.api.routes import process as process_module

    fake_proc = MagicMock()
    fake_proc.poll.return_value = None
    fake_proc.pid = 99
    fake_proc.stdout = iter(
        [
            "NIKO_COORDINATOR_STATUS=READY",
            "سطر تجريبي من مخرجات المنسق",
            "سطر ثانٍ",
        ]
    )

    test_client = TestClient(app)
    try:
        with patch("src.api.routes.process.subprocess.Popen", return_value=fake_proc):
            r = test_client.post("/api/process/start", json={"type": "coordinator"})
        assert r.status_code == 200 and r.json()["success"] is True

        # انتظار وصول السطر من خيط القراءة الخلفي (بمهلة صارمة)
        deadline = time.monotonic() + 5.0
        found = False
        while time.monotonic() < deadline and not found:
            logs = test_client.get("/api/logs").json().get("logs", [])
            found = any("سطر تجريبي من مخرجات المنسق" in ln for ln in logs)
            if not found:
                time.sleep(0.1)
        assert found, "لم تصل مخرجات العملية الفرعية إلى السجلات الحية عبر reader_thread"
    finally:
        # تنظيف الحالة العامة حتى لا تلوث بقية الاختبارات
        with process_module._proc_lock:
            process_module._active_process = None
            process_module._active_proc_type = None
