#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/run_timed_fleet_test.py
تشغيل أسطول حسابات تجريبي لمدة محددة بالدقائق مع مراقبة حية وعرض تقرير ختامي.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

# إعداد المسارات
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from src.services.coordinator_v4 import CoordinatorV4
from src.utils.logger import logger


async def run_timed_test(bots: list[str], duration_minutes: float) -> None:
    duration_seconds = duration_minutes * 60.0
    print("\n" + "═" * 70)
    print(f" ⏱️   بدء الاختبار الزمني للأسطول: {duration_minutes:.1f} دقيقة ({duration_seconds:.0f} ثانية)")
    print(f" 🤖  الحسابات المختارة: {', '.join(bots) if bots else 'كافة الحسابات المفعلة'}")
    print("═" * 70 + "\n")

    coordinator = CoordinatorV4()

    # تعديل إعدادات المنسق ليتناسب مع وقت التجربة القصير (بدون استراحة خلال الـ 8 دقائق)
    coordinator.max_runtime_h = (duration_seconds / 3600.0) + 0.1
    coordinator.rest_every_min = 9999.0

    async def auto_stop_timer():
        """مؤقت للإيقاف الآلي وعرض عداد تنازلي دوري."""
        start = time.time()
        while True:
            await asyncio.sleep(30.0)
            elapsed = time.time() - start
            remaining = duration_seconds - elapsed
            if remaining <= 0:
                print(f"\n⏰ [المؤقت] اكتمل وقت الاختبار المحدد ({duration_minutes:.1f} دقيقة) — جاري الإيقاف النظيف...")
                coordinator.running = False
                break
            else:
                rem_m = int(remaining // 60)
                rem_s = int(remaining % 60)
                print(f"⏳ [المؤقت] الوقت المتبقي للاختبار: {rem_m:02d}:{rem_s:02d}")

    timer_task = asyncio.create_task(auto_stop_timer())

    try:
        await coordinator.run(*bots)
    except (asyncio.CancelledError, KeyboardInterrupt):
        print("\n🛑 مقاطعة يدوية للاختبار.")
    finally:
        if not timer_task.done():
            timer_task.cancel()


def main():
    parser = argparse.ArgumentParser(description="تشغيل أسطول المنسق لمدة محددة بالدقائق")
    parser.add_argument("bots", nargs="*", default=["bot1", "bot3", "bot4", "bot5", "bot6"], help="أسماء الحسابات")
    parser.add_argument("--duration", type=float, default=6.0, help="مدة التشغيل بالدقائق (افتراضياً: 6 دقائق)")
    args = parser.parse_args()

    try:
        asyncio.run(run_timed_test(args.bots, args.duration))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
