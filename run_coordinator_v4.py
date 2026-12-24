#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════╗
║   🤖 Niko Smart Coordinator v4 — نقطة التشغيل التنفيذية        ║
╠══════════════════════════════════════════════════════════════════╣
║  المعمارية:                                                      ║
║  • موجه بالأحداث بالكامل (Event-Driven Architecture)             ║
║  • غير متزامن بنسبة 100% (Async I/O عبر asyncio)                ║
║  • فصل المسح (Scanner Producer) عن الاقتناص (Sniper Consumer)   ║
║  • تشغيل كتيبتين متزامنتين (غرفتان بالتوازي)                     ║
║  • مؤقت الميلي ثانية مع تعويض تأخير الشبكة وانزياح السيرفر Δt   ║
║  • فحص صحي واسترداد تلقائي للتوكنات من SQLite                   ║
╠══════════════════════════════════════════════════════════════════╣
║  الاستخدام:                                                     ║
║    python run_coordinator_v4.py                                 ║
║    python run_coordinator_v4.py bot1 bot2                       ║
╚══════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence

# ضبط ترميز الطرفية في ويندوز لمنع أي مشاكل ترميز
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from src.services.coordinator_v4 import CoordinatorV4

_STATUS_EVENT_ENV = "NIKO_COORDINATOR_STATUS_EVENT"
_STATUS_READY = "NIKO_COORDINATOR_STATUS=READY"
_STATUS_FAILED = "NIKO_COORDINATOR_STATUS=FAILED"


def _emit_process_status(ready: bool) -> None:
    """إرسال marker الجاهزية للوحة عند التشغيل مُدار من FastAPI."""
    if os.environ.get(_STATUS_EVENT_ENV) != "1":
        return
    status = _STATUS_READY if ready else _STATUS_FAILED
    sys.stdout.write(f"{status}\n")
    sys.stdout.flush()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Niko Smart Coordinator v4 — نقطة التشغيل التنفيذية الموجهة بالأحداث",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--region",
        choices=("ar", "in"),
        default="in",
        help="تحديد المنطقة/السيرفر (الافتراضي في مشروع الهند: in).",
    )
    parser.add_argument("bots", nargs="*", help="أسماء الحسابات المراد تشغيلها (افتراضياً: جميع حسابات الهند المفعّلة)")
    args = parser.parse_args(argv)

    selected_bots = [b.lower() for b in args.bots if b.strip()]
    region = args.region
    coordinator = CoordinatorV4(region=region)
    try:
        started = asyncio.run(
            coordinator.run(*selected_bots, on_ready=_emit_process_status)
        )
    except KeyboardInterrupt:
        _emit_process_status(False)
        return 0
    except Exception as e:
        _emit_process_status(False)
        print(f"\n❌ خطأ غير متوقع: {e}")
        return 1
    if not started:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
