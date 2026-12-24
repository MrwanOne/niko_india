"""
tests/test_route_frontend_parity.py — اختبار توافق مسارات الواجهة الأمامية مع مسارات FastAPI.

يستخرج كل مسار API حرفي مستدعى من الواجهة الأمامية (static/js/api.js و
static/js/phone-panel.js) بتعبير نمطي (regex) فوق مصدر الملفات، ثم يتحقق من أن كل
مسار مسجَّل فعليًا في تطبيق FastAPI بطريقة HTTP متوافقة (POST/GET).

هذا الاختبار هو صمام الأمان ضد إعادة ظهور أخطاء 404 مثل التعارض التاريخي بين
/api/send_otp (الواجهة) و /api/register/send_otp (الخادم القديم).

ملاحظة تنفيذية: الموجّهات (routers) المضمَّنة تظهر ضمن app.routes ككائنات
متجاولة (Nested Routers) ولا تكشف مساراتها مباشرة، لذا نعتمد على مخطط
app.openapi() الذي يُفلَط (Flatten) كل المسارات المسجلة مع طرقها، بينما نستخدم
المشي العودي فوق app.routes فقط للتحقق من مسارات WebSocket.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import pytest

from src.api.main import app

# ─── مواضع ملفات الواجهة الأمامية ───────────────────────────────────────────
_ROOT = Path(__file__).resolve().parents[1]
_API_JS = _ROOT / "static" / "js" / "api.js"
_PHONE_PANEL_JS = _ROOT / "static" / "js" / "phone-panel.js"

# أدنى عدد متوقع للمسارات الفريدة المستدعاة من الواجهة (حارس ضد انكسار المحلل)
_MIN_EXPECTED_FRONTEND_PATHS = 28

# مسار WebSocket المتوقع في الواجهة الخلفية
_EXPECTED_WS_PATH = "/ws/events"

# الطرق HTTP التي يتعرف عليها مخطط OpenAPI
_HTTP_METHOD_KEYS = {"get", "post", "put", "delete", "patch", "head", "options", "trace"}

# استدعاءات _request في api.js
_REQUEST_CALL_RE = re.compile(r"_request\s*\(")
# علامة تحديد الطريقة POST ضمن كائن الخيارات لنفس الاستدعاء
_METHOD_POST_RE = re.compile(r"method\s*:\s*['\"]POST['\"]")
# كل تكرارات المسارات الحرفية بين علامتي اقتباس مفردين/مزدوجين (مع إرجاع مرجع خلفي)
_LITERAL_API_PATH_RE = re.compile(r"(['\"])(/api/[^'\"]*)\1")
# كل القوالب النصية (template literals) التي تبدأ بـ /api/ حتى علامة الاغلاق
_TEMPLATE_API_PATH_RE = re.compile(r"(`)(/api/[^`]*)\1")
# استيفاءات ${...} داخل القوالب النصية
_INTERPOLATION_RE = re.compile(r"\$\{[^}]*\}")


# ─── أدوات تحليل مصدر JavaScript ────────────────────────────────────────────
def _read_js_string(source: str, start: int) -> Tuple[str, int]:
    """قراءة سلسلة JavaScript (اقتباس مفرد/مزدوج أو backtick) بدءًا من موضع محدد.

    Args:
        source: النص الكامل للمصدر.
        start: موضع علامة الفتح (index).

    Returns:
        زر (محتوى السلسلة، موضع ما بعد علامة الإغلاق).
    """
    quote = source[start]
    parts: List[str] = []
    i = start + 1
    while i < len(source):
        ch = source[i]
        if ch == "\\":
            parts.append(source[i : i + 2])
            i += 2
            continue
        if ch == quote:
            return "".join(parts), i + 1
        parts.append(ch)
        i += 1
    raise ValueError(f"سلسلة JavaScript غير مغلقة عند الموضع {start}")


def _matching_paren(source: str, open_idx: int) -> int | None:
    """إيجاد موضع القوس الهابط المطابق لقوس افتتاحي مع تخطي النصوص المقتبسة.

    Args:
        source: النص الكامل للمصدر.
        open_idx: موضع القوس الافتتاحي "(".

    Returns:
        موضع القوس المطابق، أو None إن لم يوجد.
    """
    quote: str | None = None
    depth = 0
    i = open_idx
    while i < len(source):
        ch = source[i]
        if quote is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _normalize_api_path(raw: str) -> str:
    """تنظيف مسار خام: إزالة استيفاءات ${...} وسلسلة الاستعلام ?... لاستخراج البادئة.

    Args:
        raw: المسار الخام كما ظهر في المصدر (قد يحوي استيفاءات واستعلامًا).

    Returns:
        المسار النظيف على الشكل /api/... دون استعلام.
    """
    without_interpolation = _INTERPOLATION_RE.sub("", raw)
    return without_interpolation.split("?", 1)[0]


def _extract_url_from_call(call_text: str) -> str | None:
    """استخراج مسار URL من نص استدعاء _request (الحجة النصية الأولى).

    Args:
        call_text: نص يبدأ بالقوس الافتتاحي "(" للاستدعاء.

    Returns:
        المسار النظيف أو None إن لم تكن الحجة الأولى سلسلة /api/...
    """
    body = call_text[1:].lstrip()
    if not body or body[0] not in "'\"`":
        return None
    try:
        raw, _ = _read_js_string(body, 0)
    except ValueError:
        return None
    path = _normalize_api_path(raw)
    return path if path.startswith("/api/") else None


def _collect_frontend_api_calls() -> Dict[str, Set[str]]:
    """جمع كل مسارات /api/ المستدعاة من ملفات الواجهة الأمامية مع طرقها.

    الطريقة تُستنتج من خيارات نفس الاستدعاء: وجود "method: 'POST'" داخل كتلة
    الاستدعاء يعني POST، وما دونه (fetch الافتراضي) يعني GET.

    Returns:
        قاموس: المسار ← مجموعة الطرق ({"POST"} أو {"GET"}).
    """
    calls: Dict[str, Set[str]] = {}
    for js_file in (_API_JS, _PHONE_PANEL_JS):
        assert js_file.exists(), f"ملف الواجهة الأمامية غير موجود: {js_file}"
        source = js_file.read_text(encoding="utf-8")

        # 1) استدعاءات _request مع استنتاج الطريقة من كتلة الخيارات نفسها
        for match in _REQUEST_CALL_RE.finditer(source):
            open_idx = match.end() - 1
            close_idx = _matching_paren(source, open_idx)
            if close_idx is None:
                continue
            call_slice = source[open_idx : close_idx + 1]
            path = _extract_url_from_call(call_slice)
            if path is None:
                continue
            method = "POST" if _METHOD_POST_RE.search(call_slice) else "GET"
            calls.setdefault(path, set()).add(method)

        # 2) مسح شامل لكل التكرارات الحرفية '/api/...' (حارس إضافي خارج _request)
        for _, raw in _LITERAL_API_PATH_RE.findall(source):
            path = _normalize_api_path(raw)
            # مسار بلا كتلة استدعاء (مثل EventSource) → الطريقة الافتراضية GET
            calls.setdefault(path, {"GET"})

        # 3) مسح القوالب النصية `/api/...?...` مع تجريد الاستيفاءات وسلسلة الاستعلام
        for _, raw in _TEMPLATE_API_PATH_RE.findall(source):
            path = _normalize_api_path(raw)
            calls.setdefault(path, {"GET"})
    return calls


# ─── أدوات فحص المسارات المسجلة في التطبيق ──────────────────────────────────
def _registered_openapi_paths() -> Dict[str, Set[str]]:
    """بناء خريطة المسارات المسجلة في FastAPI إلى طرقها من مخطط OpenAPI.

    يُفضَّل openapi() لأنه يفلطط المسارات القادمة من الموجّهات المتداخلة تلقائيًا.

    Returns:
        قاموس: المسار ← مجموعة الطرق (بأحرف كبيرة مثل POST/GET).
    """
    schema: Dict[str, Any] = app.openapi()
    result: Dict[str, Set[str]] = {}
    for path, operations in schema["paths"].items():
        methods = {
            str(key).upper() for key in operations if str(key).lower() in _HTTP_METHOD_KEYS
        }
        result[path] = methods
    return result


def _iter_routes(routes: List[Any]) -> Iterator[Any]:
    """المشي العودي فوق app.routes مع النزول إلى الموجّهات المتداخلة.

    الكائنات التي تملك خاصية .routes تُعامل كحاويات تُستكشف، والبقية تُعاد كأوراق.

    Args:
        routes: قائمة كائنات المسارات (من app.routes أو من موجّه متداخل).

    Yields:
        كائنات المسارات الورقية (Route / APIRoute / APIWebSocketRoute ...).
    """
    for route in routes:
        if hasattr(route, "routes"):
            yield from _iter_routes(list(route.routes))
        else:
            yield route


def _registered_websocket_paths() -> Set[str]:
    """جمع مسارات WebSocket المسجلة في التطبيق (بأنواع APIWebSocketRoute/WebSocketRoute)."""
    ws_paths: Set[str] = set()
    for route in _iter_routes(list(app.routes)):
        if type(route).__name__ in ("APIWebSocketRoute", "WebSocketRoute"):
            ws_paths.add(str(route.path))
    return ws_paths


# ─── الاختبارات ─────────────────────────────────────────────────────────────
def test_frontend_paths_are_registered_in_backend() -> None:
    """كل مسار API تستدعيه الواجهة الأمامية يجب أن يكون مسجلًا في FastAPI (وإلا 404)."""
    frontend = _collect_frontend_api_calls()
    assert len(frontend) >= _MIN_EXPECTED_FRONTEND_PATHS, (
        "انكسر محلل مسارات الواجهة الأمامية: العدد المستخرج "
        f"({len(frontend)}) أقل من المتوقع ({_MIN_EXPECTED_FRONTEND_PATHS})"
    )
    registered = _registered_openapi_paths()
    missing = sorted(path for path in frontend if path not in registered)
    assert not missing, (
        f"مسارات مستدعاة من الواجهة الأمامية غير مسجلة في FastAPI (خطأ 404): {missing}. "
        f"المسارات المسجلة: {sorted(registered)}"
    )


def test_frontend_methods_are_compatible_with_backend() -> None:
    """طريقة الاستدعاء الأمامية (POST/GET) يجب أن تدعمها النقطة المسجلة في الخادم."""
    frontend = _collect_frontend_api_calls()
    registered = _registered_openapi_paths()
    incompatible: Dict[str, Dict[str, object]] = {}
    for path, methods in sorted(frontend.items()):
        backend_methods = registered.get(path)
        if backend_methods is None:
            incompatible[path] = {"error": "path_not_registered"}
            continue
        unsupported = sorted(methods - backend_methods)
        if unsupported:
            incompatible[path] = {
                "frontend_methods": sorted(methods),
                "backend_methods": sorted(backend_methods),
            }
    assert not incompatible, (
        f"طرق HTTP غير متوافقة بين الواجهة والخادم: {incompatible}"
    )


def test_send_otp_path_regression() -> None:
    """حارس الانحدار التاريخي: الواجهة تستدعي /api/send_otp (وليس /api/register/send_otp)."""
    frontend = _collect_frontend_api_calls()
    assert "/api/send_otp" in frontend, (
        "لم يُعثر على /api/send_otp في استدعاءات الواجهة الأمامية — تحقق من api.js"
    )
    registered = _registered_openapi_paths()
    assert "/api/send_otp" in registered, (
        "انحدار 404: /api/send_otp غير مسجلة في FastAPI "
        f"(المسارات المسجلة: {sorted(registered)})"
    )
    assert "POST" in frontend["/api/send_otp"]
    assert "POST" in registered["/api/send_otp"]


def test_websocket_events_route_is_registered() -> None:
    """نقطة نهاية WebSocket المسماة /ws/events يجب أن تكون مسجلة في app.routes."""
    ws_paths = _registered_websocket_paths()
    assert _EXPECTED_WS_PATH in ws_paths, (
        f"مسار WebSocket {_EXPECTED_WS_PATH} غير مسجل (الموجود: {sorted(ws_paths)})"
    )
