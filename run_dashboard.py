#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نقطة تشغيل موحّدة للوحة FastAPI على Linux وmacOS وWindows."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config.settings import get
from src.api.server import run_dashboard_server


def _build_parser() -> argparse.ArgumentParser:
    """إنشاء parser متوافق مع الواجهة القديمة والـlaunchers الجديدة."""
    parser = argparse.ArgumentParser(
        description="Niko Clean Dashboard — FastAPI + WebSocket",
    )
    parser.add_argument(
        "port_positional",
        nargs="?",
        type=int,
        help="رقم المنفذ (اختياري، من legacy launcher)",
    )
    parser.add_argument(
        "host_positional",
        nargs="?",
        help="عنوان الاستماع (اختياري، من legacy launcher)",
    )
    parser.add_argument("--port", type=int, help="رقم المنفذ")
    parser.add_argument("--host", help="عنوان الاستماع")
    parser.add_argument(
        "--reload",
        action="store_true",
        help="إعادة تحميل uvicorn عند تغيّر الملفات (للتطوير فقط)",
    )
    return parser


def _resolve_options(argv: Sequence[str] | None = None) -> tuple[str, int, bool]:
    """توحيد positional flags وإرجاع host/port/reload الفعّالة."""
    args = _build_parser().parse_args(argv)
    host = args.host or args.host_positional or str(get("dashboard.host", "127.0.0.1"))
    port = args.port or args.port_positional or int(get("dashboard.port", 5051))
    if not 1 <= port <= 65535:
        raise ValueError(f"رقم المنفذ غير صالح: {port}")
    return host, port, bool(args.reload)


def _run_uvicorn(host: str, port: int, reload: bool) -> None:
    """تشغيل Uvicorn مع خادم يدعم الإيقاف النظيف وإعادة التحميل."""
    run_dashboard_server(host=host, port=port, reload=reload)


def main(argv: Sequence[str] | None = None) -> int:
    """تشغيل لوحة FastAPI عبر uvicorn مع معالجة الإيقاف بلطف."""
    os.chdir(_ROOT)
    try:
        host, port, reload = _resolve_options(argv)
    except (SystemExit, ValueError):
        raise

    print(f"🇮🇳 تشغيل لوحة Niko India (FastAPI + WebSocket) على http://{host}:{port}")
    print("اضغط Ctrl+C للإيقاف.")

    try:
        _run_uvicorn(host=host, port=port, reload=reload)
    except KeyboardInterrupt:
        print("\nتم إيقاف لوحة التحكم.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
