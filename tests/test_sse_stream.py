"""
tests/test_sse_stream.py — اختبار بث الأحداث اللحظية عبر SSE (GET /api/events/stream).

السيناريو: يفتح الاختبار تدفّق SSE عبر TestClient (httpx stream)، ثم ينشر حدثًا
seat_update من خيط خلفي عبر POST /api/events/publish، ويقرأ أسطر التدفّق حتى وصول
سطر data: ويتحقق من حمولته JSON.

التصميم:
- النشر دوري (كل 0.5 ثانية) لتفادي سباق تسجيل المشترك: قائمة المشتركين تُملأ
  فقط عندما يبدأ مولّد الاستجابة بالعمل فعليًا.
- القراءة تتم في خيط خلفي يغذي طابورًا، بينما ينتظر الخيط الرئيسي بمهلة صارمة
  (deadline) باستخدام time.monotonic — فشل واضح إذا تجاوز الحد.
- التوثيق فقط (بدون اختبار): آلية الإبقاء على الاتصال حيًا (keep-alive) تُصدر
  تعليق ': ping' كل 30 ثانية خمولاً (asyncio.wait_for بوقت 30 في
  src/api/routes/logs.py). لا يُختبر ذلك هنا لأنه يبطئ الاختبار إلى ما يتجاوز
  30 ثانية؛ إجمالي زمن هذا الاختبار يبقى دون 15 ثانية بكثير (~1 ثانية).
"""
from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from src.api.main import app

# المهلة الصارمة لانتظار وصول سطر data: من تدفق SSE
_STREAM_DEADLINE_SECONDS = 10.0
# الفاصل بين محاولات النشر من الخيط الخلفي (لتجاوز سباق تسجيل المشترك)
_PUBLISH_INTERVAL_SECONDS = 0.5
# تأخير بسيط قبل أول نشر لتهيئة التدفق
_INITIAL_DELAY_SECONDS = 0.3

# حمولة الحدث المنشور (مطابقة لصيغة أحداث مقاعد الغرفة)
_SEAT_UPDATE_PAYLOAD: Dict[str, Any] = {
    "type": "seat_update",
    "data": {"seats": [{"orderNo": 1, "isOccupied": True}]},
}


def _publisher(
    test_client: TestClient,
    stop_event: threading.Event,
    errors: List[str],
) -> None:
    """خيط خلفي ينشر الحدث دوريًا عبر POST /api/events/publish حتى إشارة التوقف.

    Args:
        test_client: عميل الاختبار نفسه المستخدم للتدفق (حلقة أحداث مشتركة).
        stop_event: حدث يوقف الحلقة عند وصول الحدث إلى المشترك.
        errors: قائمة لتجميع أخطاء النشر لأغراض التشخيص فقط.
    """
    time.sleep(_INITIAL_DELAY_SECONDS)
    while not stop_event.is_set():
        try:
            resp = test_client.post("/api/events/publish", json=_SEAT_UPDATE_PAYLOAD)
            if resp.status_code != 200:
                errors.append(f"publish status {resp.status_code}: {resp.text[:200]}")
        except Exception as exc:  # noqa: BLE001 — النشر قد يفشل أثناء إغلاق التدفق
            errors.append(f"publish exception: {exc}")
        time.sleep(_PUBLISH_INTERVAL_SECONDS)


def _reader(response: Response, lines_queue: "queue.Queue[Optional[str]]") -> None:
    """خيط قارئ يستهلك أسطر تدفق SSE ويغذيها إلى طابور للخيط الرئيسي.

    Args:
        response: استجابة httpx المتدفقة من TestClient.
        lines_queue: الطابور المستقبل للأسطر (None عند انتهاء التدفق).
    """
    try:
        for line in response.iter_lines():
            lines_queue.put(line)
    except Exception:  # noqa: BLE001 — يُتوقع استثناء عند إغلاق التدفق من الأعلى
        pass
    finally:
        lines_queue.put(None)


def test_sse_stream_receives_published_seat_update() -> None:
    """الحدث المنشور عبر /api/events/publish يصل إلى مشترك SSE بحمولة صحيحة."""
    publish_errors: List[str] = []
    stop_event = threading.Event()
    lines_queue: "queue.Queue[Optional[str]]" = queue.Queue()

    test_client = TestClient(app)
    publisher: Optional[threading.Thread] = None
    reader: Optional[threading.Thread] = None
    with test_client:
        stream_cm = test_client.stream("GET", "/api/events/stream")
        try:
            with stream_cm as resp:
                # 1) التحقق من حالة الاتصال ونوع المحتوى
                assert resp.status_code == 200, (
                    f"تدفق SSE أعاد الحالة {resp.status_code} بدلًا من 200"
                )
                assert "text/event-stream" in resp.headers.get("content-type", ""), (
                    "نوع المحتوى لتدفق SSE يجب أن يحتوي text/event-stream — "
                    f"الفعلي: {resp.headers.get('content-type')}"
                )

                # 2) بدء النشر والقراءة المتزامنة
                publisher = threading.Thread(
                    target=_publisher,
                    args=(test_client, stop_event, publish_errors),
                    daemon=True,
                )
                reader = threading.Thread(
                    target=_reader,
                    args=(resp, lines_queue),
                    daemon=True,
                )
                publisher.start()
                reader.start()

                # 3) انتظار handshake ثم سطر data: فعلي بمهلة صارمة (hard deadline)
                deadline = time.monotonic() + _STREAM_DEADLINE_SECONDS
                connected_payload: Optional[Dict[str, Any]] = None
                event_payload: Optional[Dict[str, Any]] = None
                while time.monotonic() < deadline and event_payload is None:
                    remaining = max(0.0, deadline - time.monotonic())
                    try:
                        line = lines_queue.get(timeout=remaining)
                    except queue.Empty:
                        break
                    if line is None:
                        break
                    if not line.startswith("data:"):
                        continue
                    payload = json.loads(line[len("data:") :].strip())
                    if payload.get("type") == "connected":
                        connected_payload = payload
                        continue
                    event_payload = payload

                assert connected_payload is not None, (
                    "لم يصل حدث الاتصال handshake 'connected' عبر تدفق SSE"
                )
                assert event_payload is not None, (
                    f"لم يصل أي حدث فعلي عبر تدفق SSE خلال "
                    f"{_STREAM_DEADLINE_SECONDS} ثانية من نشر الحدث. "
                    f"أخطاء النشر: {publish_errors or 'لا يوجد'}"
                )

                # 4) التحقق من حمولة JSON للحدث
                payload = event_payload
                assert payload["type"] == "seat_update", (
                    f"نوع الحدث المتوقع seat_update لكن الواقع: {payload.get('type')}"
                )
                seats = payload["data"]["seats"]
                assert isinstance(seats, list) and len(seats) >= 1
                assert seats[0]["orderNo"] == 1, (
                    f"seats[0].orderNo المتوقع 1 لكن الواقع: {seats[0].get('orderNo')}"
                )
                assert seats[0]["isOccupied"] is True
        finally:
            # إيقاف النشر وإنهاء الخيوط ثم إغلاق سياق التدفق (ضمان التنظيف دائمًا)
            stop_event.set()
            lines_queue.put(None)
            if publisher is not None and publisher.is_alive():
                publisher.join(timeout=2.0)
            if reader is not None and reader.is_alive():
                reader.join(timeout=2.0)
