#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║   Niko Party — Lucky Gift Pool Telemetry & Analyzer (مراقب تخزين هدايا الحظ) ║
║   أداة رصد صامتة (Passive) لتحليل تخزين الهدايا الصفراء وضربات الخضراء      ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  طريقة التشغيل:                                                              ║
║    # مراقبة غرف محددة (بوت مراقب صامت لكل غرفة):                            ║
║    python3 niko_lucky_monitor.py --rooms 2104497 1953210                     ║
║                                                                              ║
║    # اختيار أعلى 5 غرف نشطة تلقائياً ومراقبتها بالتوازي:                     ║
║    python3 niko_lucky_monitor.py --auto-top 5 --alert-threshold 50000        ║
║                                                                              ║
║    # تحديد بوتات مراقبة معينة:                                               ║
║    python3 niko_lucky_monitor.py --rooms 2104497 --accounts bot1             ║
║                                                                              ║
║    # عرض التقرير التحليلي من البيانات المسجلة (بدون اتصال):                  ║
║    python3 niko_lucky_monitor.py --report                                    ║
║    python3 niko_lucky_monitor.py --report --room 2104497                     ║
║                                                                              ║
║    # تصدير الضربات الكبرى إلى CSV للتحليل في Excel:                          ║
║    python3 niko_lucky_monitor.py --export-csv data/big_hits.csv              ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import sys
import time
from datetime import datetime
from typing import Any, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from config.settings import get
from src.domain.account_pool import AccountPool
from src.infrastructure.client.base_client import AsyncNikoClient
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.services.lucky_telemetry import (
    BigHitSnapshot,
    LuckyGiftEvent,
    LuckyPoolTelemetryTracker,
    LuckyTelemetryStore,
    RoomPoolState,
)
from src.utils.logger import logger

try:
    from src.infrastructure.network.starlink_manager import StarlinkMultiProxyService as _SMEPService
    _SMEP_AVAILABLE = True
except ImportError:
    _SMEP_AVAILABLE = False


def _fmt_time(ts: float) -> str:
    if ts <= 0:
        return "--:--:--"
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def print_analysis_report(store: LuckyTelemetryStore, room_id: Optional[str] = None) -> None:
    """طباعة التقرير التحليلي الكامل من قاعدة البيانات SQLite."""
    report = store.generate_analysis_report(room_id=room_id)
    ov = report["overview"]

    print("\n" + "╔" + "═" * 76 + "╗")
    title = f"📊 تقرير تحليل تخزين هدايا الحظ (غرفة {room_id})" if room_id else "📊 تقرير تحليل تخزين هدايا الحظ (كافة الغرف)"
    print(f"║ {title:<74} ║")
    print("╚" + "═" * 76 + "╝")

    if ov["total_events"] == 0:
        print("ℹ️  لا توجد بيانات مسجلة بعد في قاعدة البيانات. شغّل المراقب أولاً لجمع الأحداث.\n")
        return

    print(f"  • إجمالي أحداث هدايا الحظ : {ov['total_events']:,}")
    print(f"  • 🟡 الصفراء (تخزين)      : إنفاق {ov['yellow_spent']:,} | استرداد {ov['yellow_rebate']:,} | صافي مخزّن {ov['yellow_net_stored']:+,}")
    print(f"  • 🟢 الخضراء (مضاعفات)    : إنفاق {ov['green_spent']:,} | استرداد {ov['green_rebate']:,} | RTP = {ov['green_rtp_percent']:.1f}%")
    print(f"  • 💰 الإجمالي الكلي        : إنفاق {ov['total_spent']:,} | استرداد {ov['total_rebate']:,} | صافي {ov['net_stored']:+,} | RTP = {ov['rtp_percent']:.1f}%")
    print(f"  • 🏆 أعلى مضاعف مسجّل     : {ov['max_multiplier']}x | إجمالي الضربات الكبرى: {ov['total_big_hits']}")

    print("\n" + "─" * 78)
    print(" 🎯 تحليل عتبة التخزين قبل خروج الضربات الكبرى (هل التخزين على مستوى الغرفة؟)")
    print("─" * 78)
    for label, key in [("100x+", "100x_plus"), ("500x+", "500x_plus"), ("1000x+", "1000x_plus")]:
        tier = report["tiers"][key]
        if tier["count"] == 0:
            print(f"  [{label:<6}] لا توجد ضربات مسجلة بعد.")
            continue
        cd_room = f"{tier['avg_room_cooldown_s']}s" if tier["avg_room_cooldown_s"] is not None else "—"
        cd_gift = f"{tier['avg_gift_cooldown_s']}s" if tier["avg_gift_cooldown_s"] is not None else "—"
        print(
            f"  [{label:<6}] العدد={tier['count']:<3} | متوسط تخزين الغرفة={tier['avg_room_stored_before']:,.0f} "
            f"(أدنى {tier['min_room_stored_before']:,} / أعلى {tier['max_room_stored_before']:,}) | "
            f"متوسط الصفراء={tier['avg_yellow_stored_before']:,.0f} | تهدئة غرفة={cd_room} | تهدئة هدية={cd_gift}"
        )

    if report["rooms"]:
        print("\n" + "─" * 78)
        print(" 🏠 ملخص الغرف المراقَبة:")
        print(f"  {'الغرفة':<10} | {'صفراء مخزنة':>12} | {'خضراء RTP':>9} | {'صافي كلي':>11} | {'أعلى X':>6} | {'100x+':>5} | {'500x+':>5}")
        print("  " + "-" * 74)
        for r in report["rooms"][:15]:
            print(
                f"  {r['room_id']:<10} | {r['yellow_net_stored']:>+12,} | {r['green_rtp_percent']:>8.1f}% | "
                f"{r['net_stored']:>+11,} | {r['max_multiplier']:>5}x | {r['big_hits_100x']:>5} | {r['big_hits_500x']:>5}"
            )

    if report["gifts"]:
        print("\n" + "─" * 78)
        print(" 🎁 أداء هدايا الحظ (صفراء vs خضراء):")
        print(f"  {'النوع':<4} | {'المعرف':<7} | {'الاسم':<18} | {'سحبات':>7} | {'الإنفاق':>11} | {'RTP%':>6} | {'أعلى X':>6} | {'تهدئة':>7}")
        print("  " + "-" * 74)
        for g in report["gifts"][:15]:
            icon = "🟢" if g["gift_color"] == "green" else "🟡"
            cd = f"{g['avg_cooldown_s']}s" if g["avg_cooldown_s"] is not None else "—"
            name = (g["goods_name"] or "")[:18]
            print(
                f"  {icon:<3} | {g['goods_id']:<7} | {name:<18} | {g['total_draws']:>7,} | "
                f"{g['total_spent']:>11,} | {g['rtp_percent']:>5.1f}% | {g['max_multiplier']:>5}x | {cd:>7}"
            )

    if report["recent_big_hits"]:
        print("\n" + "─" * 78)
        print(" ⚡ أحدث الضربات الكبرى المسجلة:")
        for h in report["recent_big_hits"][:10]:
            ts_str = _fmt_time(float(h["ts"]))
            icon = "🟢" if h["gift_color"] == "green" else "🟡"
            print(
                f"  [{ts_str}] غرفة {h['room_id']} | {icon} {h['goods_name']} "
                f"({h['goods_num']}x × {h['receiver_count']} مستلم) → 🏆 {h['effective_multiplier']}x "
                f"(+{h['total_rebate']:,}) | تخزين صفراء قبلها: {h['room_yellow_since_last_hit_stored']:+,}"
            )
    print()


class LuckyPoolMonitorApp:
    """التطبيق التفاعلي لمراقبة تخزين هدايا الحظ بصمت عبر عدة غرف بالتوازي."""

    def __init__(
        self,
        *,
        rooms: list[str],
        auto_top: int,
        accounts: list[str],
        db_path: str,
        big_hit_x: int,
        alert_threshold: int,
        refresh_seconds: float,
    ) -> None:
        self.requested_rooms = rooms
        self.auto_top = auto_top
        self.specific_accounts = accounts
        self.refresh_seconds = max(3.0, refresh_seconds)

        self.pool = AccountPool()
        self.store = LuckyTelemetryStore(db_path=db_path)
        self.tracker = LuckyPoolTelemetryTracker(
            store=self.store,
            big_hit_multiplier=big_hit_x,
            hot_room_yellow_threshold=alert_threshold,
            on_big_hit=self._on_big_hit,
            on_hot_room=self._on_hot_room,
            on_lucky_gift=self._on_lucky_gift,
        )

        self._smep_service: Any = None
        self._observer_assignments: list[tuple[AsyncNikoClient, NikoSocketClient, str]] = []
        self._stop_event = asyncio.Event()
        self._start_ts = time.time()

    def _on_lucky_gift(self, event: LuckyGiftEvent, room: RoomPoolState) -> None:
        icon = "🟢" if event.is_green else "🟡"
        mult_str = f" | {event.effective_multiplier}x" if event.effective_multiplier > 0 else ""
        print(
            f"  {icon} [{_fmt_time(event.timestamp)}] غرفة {event.room_id} | "
            f"{event.sender_nickname}: {event.goods_name} ×{event.goods_num}"
            f"{f' (لـ {event.receiver_count})' if event.receiver_count > 1 else ''} | "
            f"دفع {event.total_price:,} ← رجع +{event.total_rebate:,}{mult_str} | "
            f"تخزين الصفراء: {room.yellow_stored_since_last_big_hit:+,}",
            flush=True,
        )

    def _on_big_hit(self, snap: BigHitSnapshot) -> None:
        icon = "🟢" if snap.gift_color == "green" else "🟡"
        cd_room = f"{snap.seconds_since_last_room_hit:.0f}s" if snap.seconds_since_last_room_hit is not None else "أول ضربة"
        cd_gift = f"{snap.seconds_since_last_gift_hit:.0f}s" if snap.seconds_since_last_gift_hit is not None else "أول ضربة"
        print(
            f"\n🚨🏆 [ضربة كبرى {snap.effective_multiplier}x] [{_fmt_time(snap.timestamp)}] غرفة {snap.room_id}\n"
            f"   {icon} الهدية: {snap.goods_name} (ID={snap.goods_id}) | الدفعة: {snap.goods_num} × {snap.receiver_count} مستلم\n"
            f"   💰 المدفوع: {snap.total_price:,} → المرتجع: +{snap.total_rebate:,} كوينز (المرسل: {snap.sender_nickname})\n"
            f"   📦 تخزين الغرفة قبل الضربة: كلي={snap.room_since_last_hit_stored:+,} | صفراء={snap.room_yellow_since_last_hit_stored:+,}\n"
            f"   ⏱️ التهدئة: منذ آخر ضربة بالغرفة={cd_room} | منذ آخر ضربة لنفس الهدية={cd_gift}\n"
        )

    def _on_hot_room(self, room: RoomPoolState) -> None:
        title = f" ({room.room_title})" if room.room_title else ""
        print(
            f"\n🔥🟡 [غرفة ساخنة — تخزين صفراء مرتفع!] [{_fmt_time(time.time())}] غرفة {room.room_id}{title}\n"
            f"   📦 صافي تخزين الصفراء منذ آخر ضربة كبرى: {room.yellow_stored_since_last_big_hit:+,} كوينز "
            f"(إنفاق صفراء={room.yellow_spent_since_last_big_hit:,})\n"
            f"   📊 إجمالي تخزين الغرفة: {room.net_stored:+,} | RTP حالي: {room.rtp_percent:.1f}%\n"
        )

    async def _maybe_start_smep(self) -> None:
        if not _SMEP_AVAILABLE:
            return
        if str(get("proxies.mode", "sticky")).lower() != "starlink_multiplexer":
            return

        active_names = [c.name for c in self.pool.active_clients]
        if not active_names:
            return

        cfg_base = int(get("proxies.starlink_multiplexer.base_port", 20900))
        base_port = cfg_base + 400
        host = str(get("proxies.starlink_multiplexer.host", "127.0.0.1"))

        self._smep_service = _SMEPService(base_port=base_port, num_ports=len(active_names), host=host)
        try:
            res = await self._smep_service.initialize_and_start(bot_names=active_names)
            if res.get("status") == "active":
                for bot_name, proxy_url in res.get("bot_proxies", {}).items():
                    client = self.pool.get_client(bot_name)
                    if client is not None:
                        client._proxy = proxy_url
            else:
                self._smep_service = None
        except Exception as e:
            logger.warning("LuckyMonitor [SMEP]: تعذر بدء SMEP", error=str(e))
            self._smep_service = None

    async def _discover_top_rooms(self, scout: AsyncNikoClient, limit: int) -> list[tuple[str, str]]:
        """جلب أنشط الغرف تلقائياً من قائمة الغرف الشائعة."""
        discovered: list[tuple[str, str]] = []
        try:
            res = await scout.get_popular_rooms(page=1, page_size=max(20, limit * 2))
            if res.ok() and res.data:
                items = res.data if isinstance(res.data, list) else res.data.get("list") or res.data.get("records") or []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    rid = str(item.get("roomId") or item.get("id") or "")
                    title = str(item.get("title") or item.get("roomTitle") or item.get("nickName") or "")
                    if rid and all(r[0] != rid for r in discovered):
                        discovered.append((rid, title))
                    if len(discovered) >= limit:
                        break
        except Exception as e:
            logger.warning("LuckyMonitor: فشل جلب الغرف النشطة", error=str(e))
        return discovered

    async def _fetch_pre_entry_baseline(self, client: AsyncNikoClient, room_id: str) -> None:
        """
        جلب خط الأساس التاريخي للغرفة قبل دخول المراقب عبر نقاط الإحصاء الرسمية:
          • v.statis.queryRankList4LuckyGift (إجمالي exp لهدايا الحظ في الغرفة + وقت التصفير)
          • v.statis.queryRoomContributionList (إجمالي نقاط الغرفة الحالية)
        """
        lucky_exp_total = 0
        reset_secs = 0.0
        room_score = 0

        try:
            r_lucky = await client.call(
                "vivalive-statistic",
                "v.statis.queryRankList4LuckyGift",
                "queryRankList4LuckyGift",
                {"roomId": str(room_id), "pageNo": 1, "pageSize": 50},
                form=True,
            )
            if r_lucky.ok() and isinstance(r_lucky.data, dict):
                rank_list = r_lucky.data.get("rankList") or []
                if isinstance(rank_list, list):
                    lucky_exp_total = sum(int(item.get("exp") or 0) for item in rank_list if isinstance(item, dict))
                rest_ms = int(r_lucky.data.get("restTimeMill") or 0)
                reset_secs = rest_ms / 1000.0 if rest_ms > 0 else 0.0
        except Exception as e:
            logger.debug("LuckyMonitor: تعذر جلب ترتيب هدايا الحظ قبل الدخول", room_id=room_id, error=str(e))

        try:
            r_contrib = await client.call(
                "vivalive-statistic",
                "v.statis.queryRoomContributionList",
                "queryRoomContributionList",
                {"roomId": str(room_id), "category": 1, "listType": 1},
                form=True,
            )
            if r_contrib.ok() and isinstance(r_contrib.data, dict):
                room_score = int(r_contrib.data.get("scoreTotal") or 0)
        except Exception as e:
            logger.debug("LuckyMonitor: تعذر جلب إجمالي مساهمات الغرفة", room_id=room_id, error=str(e))

        self.tracker.set_pre_entry_baseline(
            room_id,
            lucky_exp=lucky_exp_total,
            room_score=room_score,
            rank_reset_seconds=reset_secs,
        )
        reset_str = f"{int(reset_secs // 3600)}h {int((reset_secs % 3600) // 60)}m" if reset_secs > 0 else "—"
        print(
            f"      📜 [تاريخ الغرفة قبل الدخول] إجمالي حظ مسجّل (LuckyRank): {lucky_exp_total:,} | "
            f"إجمالي نقاط الغرفة: {room_score:,} | متبقي للتصفير: {reset_str}",
            flush=True,
        )

    async def start(self) -> None:
        print("\n" + "╔" + "═" * 74 + "╗")
        print("║  📡 Niko Lucky Gift Pool Telemetry — مراقب تخزين هدايا الحظ (صامت)     ║")
        print("╚" + "═" * 74 + "╝")

        await self.pool.load(None, *self.specific_accounts)
        if self.pool.active_count == 0:
            print("❌ لا توجد حسابات صالحة في accounts.json!")
            return

        await self._maybe_start_smep()
        await self.pool.open_all()

        clients = [c for c in self.pool.active_clients if c.token and c.user_id]
        if not clients:
            print("❌ لا توجد حسابات تملك جلسة (token/user_id) صالحة!")
            await self.shutdown()
            return

        target_rooms: list[tuple[str, str]] = [(r, "") for r in self.requested_rooms]
        if not target_rooms:
            want = self.auto_top if self.auto_top > 0 else min(5, len(clients))
            print(f"🔍 جاري جلب أعلى {want} غرف نشطة للمراقبة...")
            target_rooms = await self._discover_top_rooms(clients[0], want)

        if not target_rooms:
            print("❌ لم يتم العثور على غرف للمراقبة. مرّر --rooms <room_id> يدوياً.")
            await self.shutdown()
            return

        if len(target_rooms) > len(clients):
            print(f"⚠️ عدد الغرف ({len(target_rooms)}) أكبر من عدد الحسابات المتاحة ({len(clients)}) — سيتم مراقبة أول {len(clients)} غرف.")
            target_rooms = target_rooms[: len(clients)]

        print(f"🎯 ربط {len(target_rooms)} بوت مراقبة صامت (بوت لكل غرفة — بدون إرسال أي هدايا أو رسائل):")
        for idx, ((room_id, title), client) in enumerate(zip(target_rooms, clients)):
            self.tracker.register_room_title(room_id, title)
            sock = NikoSocketClient(
                bot_name=client.name,
                user_id=client.user_id,
                token=client.token,
                device_id=getattr(client, "device_id", f"lucky_obs_{idx}"),
                auto_reconnect=True,
            )
            self.tracker.attach_to_client(sock, room_id=room_id)
            connected = await sock.connect()
            if not connected:
                print(f"   ❌ [{client.name}] فشل اتصال السوكت لغرفة {room_id}")
                continue
            await asyncio.sleep(0.25)
            enter_res = await client.enter_room(room_id)
            if enter_res.ok():
                room_data = enter_res.data if isinstance(enter_res.data, dict) else {}
                real_title = str(room_data.get("title") or room_data.get("roomTitle") or title or "")
                real_rid = str(room_data.get("roomId") or room_id)
                if real_title:
                    self.tracker.register_room_title(room_id, real_title)
                label = f" ({real_title})" if real_title else ""
                print(f"   ✅ [{client.name}] يراقب غرفة {room_id} [realId={real_rid}]{label} بصمت ⚡", flush=True)
                await self._fetch_pre_entry_baseline(client, real_rid)
                self._observer_assignments.append((client, sock, room_id))
            else:
                print(f"   ⚠️ [{client.name}] تعذر دخول غرفة {room_id}: {enter_res.message}")
                await sock.close()

        if not self._observer_assignments:
            print("❌ لم ينجح أي بوت في دخول غرفته للمراقبة.")
            await self.shutdown()
            return

        print(f"\n📡 المراقبة الحية بدأت (تحديث الجدول كل {self.refresh_seconds:.0f}s | Ctrl+C للإيقاف وعرض التقرير)...\n")

        try:
            while not self._stop_event.is_set():
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.refresh_seconds)
                except asyncio.TimeoutError:
                    self._print_live_dashboard()
        finally:
            await self.shutdown()

    def _print_live_dashboard(self) -> None:
        el = int(time.time() - self._start_ts)
        m, s = divmod(el, 60)
        h, m = divmod(m, 60)
        g = self.tracker.global_state

        print(f"\n{'═' * 82}")
        print(
            f" 📡 لوحة التخزين اللحظية [{h:02d}:{m:02d}:{s:02d}] | "
            f"أحداث حظ: {g.yellow_events + g.green_events:,} | "
            f"ضربات كبرى: {g.big_hits_count} | أعلى X: {g.max_multiplier}x"
        )
        print(f"{'─' * 82}")
        print(
            f" {'الغرفة':<10} | {'📜 قبل الدخول':>13} | {'🟡 صفراء(منذ ضربة)':>17} | {'🟢 خضراء RTP':>12} | "
            f"{'📦 صافي الغرفة':>13} | {'أعلى X':>6} | {'الحالة':<8}"
        )
        print(f" {'-'*10}-+-{'-'*13}-+-{'-'*17}-+-{'-'*12}-+-{'-'*13}-+-{'-'*6}-+-{'-'*8}")

        sorted_rooms = sorted(
            self.tracker.rooms.values(),
            key=lambda r: r.yellow_stored_since_last_big_hit,
            reverse=True,
        )
        for r in sorted_rooms:
            g_rtp = (r.green_rebate / r.green_spent * 100.0) if r.green_spent > 0 else 0.0
            status = "🔥 HOT" if r.hot_alert_triggered else ("🟢 نشط" if r.total_spent > 0 else "⏳ هادئ")
            print(
                f" {r.room_id:<10} | {r.pre_entry_lucky_exp:>13,} | {r.yellow_stored_since_last_big_hit:>+17,} | {g_rtp:>11.1f}% | "
                f"{r.net_stored:>+13,} | {r.max_multiplier:>5}x | {status:<8}",
                flush=True,
            )

        # ── قسم بث السيرفر العالمي (2415 — نبض السيستم) ──
        pulse = self.tracker.get_global_pulse(window_seconds=60.0)
        if pulse["total_count"] > 0:
            print(f"{'─' * 82}")
            print(
                f" 🌐 بث السيرفر العالمي (2415) | آخر دقيقة: {pulse['last_window_count']} فوز "
                f"(+{pulse['last_window_bonus']:,}) | الإجمالي: {pulse['total_count']:,} فوز (+{pulse['total_bonus']:,})"
            )
            if pulse["top_gifts"]:
                print(f"   🔥 أكثر الهدايا صرفاً الآن على السيرفر:")
                print(f"   {'GiftID':<8} | {'الفائزون':>8} | {'إجمالي الصرف':>15} | {'أعلى جائزة':>13} | {'العدد':>7}")
                print(f"   {'-'*8}-+-{'-'*8}-+-{'-'*15}-+-{'-'*13}-+-{'-'*7}")
                for gid, info in pulse["top_gifts"]:
                    print(
                        f"   {gid:<8} | {info['count']:>8,} | {info['total_bonus']:>15,} | "
                        f"{info['max_bonus']:>13,} | {info['total_qty']:>7,}"
                    )
            if pulse["latest"]:
                print(f"   ⚡ آخر 5 فائزين على السيرفر:")
                print(f"   {'الوقت':<8} | {'اللاعب':<18} | {'GiftID':<8} | {'العدد':>6} | {'الجائزة':>13}")
                print(f"   {'-'*8}-+-{'-'*18}-+-{'-'*8}-+-{'-'*6}-+-{'-'*13}")
                for ev in pulse["latest"]:
                    nick = (ev.nickname or ev.user_id or "—")[:18]
                    print(
                        f"   {_fmt_time(ev.timestamp):<8} | {nick:<18} | {ev.gift_id:<8} | "
                        f"{ev.gift_num:>6,} | {ev.bonus:>13,}"
                    )
        print(f"{'═' * 82}", flush=True)

    def request_stop(self) -> None:
        self._stop_event.set()

    async def shutdown(self) -> None:
        print("\n🛑 جاري إيقاف المراقبة ومغادرة الغرف بنظافة...")
        for client, sock, room_id in self._observer_assignments:
            try:
                await client.leave_room(room_id)
            except Exception:
                pass
            try:
                await sock.close()
            except Exception:
                pass
        self._observer_assignments.clear()

        try:
            await self.pool.close_all()
        except Exception:
            pass

        if self._smep_service is not None:
            try:
                await self._smep_service.stop()
            except Exception:
                pass

        print_analysis_report(self.store)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Niko Party — Lucky Gift Pool Telemetry & Analyzer (مراقب تخزين هدايا الحظ)"
    )
    parser.add_argument("--rooms", nargs="+", default=[], help="معرفات الغرف المراد مراقبتها")
    parser.add_argument("--auto-top", type=int, default=0, help="مراقبة أعلى N غرف نشطة تلقائياً")
    parser.add_argument("--accounts", nargs="+", default=[], help="أسماء حسابات محددة للمراقبة")
    parser.add_argument(
        "--db",
        default=os.path.join(_HERE, "data", "lucky_telemetry.db"),
        help="مسار قاعدة بيانات SQLite",
    )
    parser.add_argument("--big-hit-x", type=int, default=100, help="عتبة المضاعف لاعتبارها ضربة كبرى (الافتراضي 100)")
    parser.add_argument("--alert-threshold", type=int, default=50000, help="عتبة تنبيه تخزين الصفراء بالغرفة (الافتراضي 50000)")
    parser.add_argument("--refresh", type=float, default=15.0, help="فاصل تحديث اللوحة الحية بالثواني")
    parser.add_argument("--report", action="store_true", help="عرض التقرير التحليلي بدون اتصال")
    parser.add_argument("--room", default=None, help="تصفية التقرير لغرفة محددة (مع --report)")
    parser.add_argument("--export-csv", default=None, help="تصدير جدول الضربات الكبرى إلى ملف CSV")
    return parser


def main() -> None:
    os.chdir(_HERE)
    parser = build_arg_parser()
    args = parser.parse_args()

    store = LuckyTelemetryStore(db_path=args.db)

    if args.export_csv:
        count = store.export_big_hits_csv(args.export_csv)
        print(f"✅ تم تصدير {count} ضربة كبرى إلى: {args.export_csv}")
        return

    if args.report:
        print_analysis_report(store, room_id=args.room)
        return

    app = LuckyPoolMonitorApp(
        rooms=args.rooms,
        auto_top=args.auto_top,
        accounts=args.accounts,
        db_path=args.db,
        big_hit_x=args.big_hit_x,
        alert_threshold=args.alert_threshold,
        refresh_seconds=args.refresh,
    )

    async def _run() -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, app.request_stop)
            except NotImplementedError:
                pass
        await app.start()

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
