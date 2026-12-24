#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║   Niko Party — Lightning Rain Hunter v1 (صائد مطر الكوينز فائق السرعة)      ║
║   مخصص حصرياً لاقتناص أحداث المطر (Red Packet Rain) بأعلى كفاءة وسرعة         ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  المميزات المعمارية والأمنية:                                                 ║
║    1. رصد لحظي عبر السوكت المباشر (< 50ms) + مسح غرف تفرعي هادئ            ║
║    2. تحييد كامل لأخطاء المتابعة والشات المغلق وقواطع الدائرة (Circuit-Free)  ║
║    3. خوارزمية محاكاة الأصابع البشرية (Gaussian Clicks & Ratio Modeling)      ║
║    4. الفوارق الزمنية الذكية (Micro-Stagger) لمنع حظر المزرعة المتزامنة      ║
║    5. تدفئة الاتصال التلقائية والمزامنة الزمنية الميكروية                    ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  طريقة التشغيل:                                                              ║
║    python3 niko_rain_hunter.py                    # تشغيل الأسطول بالكامل    ║
║    python3 niko_rain_hunter.py --rooms 2104497   # مراقبة غرفة محددة        ║
║    python3 niko_rain_hunter.py --accounts bot1 bot2                         ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import asyncio
import os
import random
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
from src.domain.room import RoomCandidate, Packet
from src.infrastructure.client.base_client import AsyncNikoClient
from src.infrastructure.socket.event_dispatcher import RealtimeEventDispatcher
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.infrastructure.socket.packet_codec import SocketPacket
from src.utils.logger import logger

# SMEP: تحميل محرك المنافذ المتعددة لستارلينك إذا كان مفعّلاً
try:
    from src.infrastructure.network.starlink_manager import StarlinkMultiProxyService as _SMEPService
    _SMEP_AVAILABLE = True
except ImportError:
    _SMEP_AVAILABLE = False



def calculate_rain_stagger(rank: int, total_squad: int) -> float:
    """
    توزيع زمني انسيابي ميكروي مخصص للمطر (Micro-Stagger Curve):
    - يمنع تدفق طلبات الحسابات في نفس الميلي ثانية (anti-bot fingerprint).
    - يضمن وصول كافة نقرات الحسابات قبل إغلاق نافذة السيرفر.
    """
    base = max(0.08, min(0.20, random.gauss(0.12, 0.03)))
    step = max(0.06, min(0.14, random.gauss(0.09, 0.02)))
    return base + (rank * step)



class RainStats:
    """إحصائيات دقيقة لجلسة صيد المطر."""
    def __init__(self) -> None:
        self.start_time = time.time()
        self.rain_events_spotted = 0
        self.rain_events_claimed = 0
        self.total_coins_earned = 0
        self.total_clicks_submitted = 0
        self.per_bot_coins: dict[str, int] = {}
        self.start_balances: dict[str, int] = {}
        self.end_balances: dict[str, int] = {}
        self._lock = asyncio.Lock()

    async def add_strike(self, bot_name: str, coins: int, clicks: int) -> None:
        async with self._lock:
            self.total_clicks_submitted += clicks
            if coins > 0:
                self.total_coins_earned += coins
                self.per_bot_coins[bot_name] = self.per_bot_coins.get(bot_name, 0) + coins

    async def record_event(self, success: bool) -> None:
        async with self._lock:
            self.rain_events_spotted += 1
            if success:
                self.rain_events_claimed += 1

    def summary(self) -> str:
        el = int(time.time() - self.start_time)
        h, r = divmod(el, 3600)
        m, s = divmod(r, 60)

        # حساب صافي الأرباح من فروقات الأرصدة الفعلية في المحافظ
        total_start = sum(self.start_balances.values()) if self.start_balances else 0
        total_end = sum(self.end_balances.values()) if self.end_balances else total_start
        real_delta = total_end - total_start
        profit = max(self.total_coins_earned, real_delta if real_delta > 0 else 0)

        lines = [
            f"\n{'═' * 70}",
            f"🌧️  ملخص جلسة صائد المطر (Lightning Rain Hunter)  [{h:02d}:{m:02d}:{s:02d}]",
            f"   ⚡ أحداث المطر المرصودة : {self.rain_events_spotted}",
            f"   🎯 الأمطار المقتنصة بنجاح: {self.rain_events_claimed}",
            f"   💰 إجمالي الأرباح الصافية : {profit:,} Coins",
            f"   👆 إجمالي النقرات الآمنة : {self.total_clicks_submitted:,}",
            f"{'─' * 70}",
        ]

        if self.start_balances:
            lines.append("   📋 كشف أرصدة البداية والنهاية والأرباح لكل بوت:")
            lines.append(f"   {'#':<3} | {'البوت':<8} | {'رصيد البداية':<13} | {'رصيد النهاية':<13} | {'صافي الربح':<12}")
            lines.append(f"   {'-'*3}-+-{'-'*8}-+-{'-'*13}-+-{'-'*13}-+-{'-'*12}")

            def _sort_key(name: str) -> int:
                digits = "".join(filter(str.isdigit, name))
                return int(digits) if digits else 999

            for idx, bname in enumerate(sorted(self.start_balances.keys(), key=_sort_key), start=1):
                s_bal = self.start_balances.get(bname, 0)
                e_bal = self.end_balances.get(bname, s_bal)
                diff = e_bal - s_bal
                # إذا كان السيرفر لم يحدّث الكوينز بعد ولكن تم تسجيل جائزة
                if diff <= 0 and bname in self.per_bot_coins:
                    diff = self.per_bot_coins[bname]
                    e_bal = s_bal + diff

                diff_str = f"+{diff:,}" if diff > 0 else ("0" if diff == 0 else f"{diff:,}")
                lines.append(f"   {idx:<3} | {bname:<8} | {s_bal:<13,d} | {e_bal:<13,d} | {diff_str} 🪙")

            lines.append(f"   {'-'*3}-+-{'-'*8}-+-{'-'*13}-+-{'-'*13}-+-{'-'*12}")
            total_diff_str = f"+{real_delta:,}" if real_delta > 0 else (f"{profit:,}" if profit > 0 else "0")
            lines.append(f"   {'المجموع':<14} | {total_start:<13,d} | {total_end:<13,d} | +{total_diff_str} 🪙")

        lines.append(f"{'═' * 70}\n")
        return "\n".join(lines)


class LightningRainHunter:
    """
    محرك الصيد المخصص لأمطار الكوينز:
    - يجمع بين الرصد اللحظي المباشر عبر السوكت (Socket Push Event)
    - والمسح التفرعي المستمر لصفحات اللوبي الشائعة (Lobby Radar)
    - تنفيذ هجوم متوازي بتمويه نقرات بشري دقيق ومهلات استقرار السيرفر.
    """

    def __init__(
        self,
        specific_rooms: Optional[list[str]] = None,
        specific_bots: Optional[list[str]] = None,
    ) -> None:
        self.specific_rooms = [str(r) for r in specific_rooms] if specific_rooms else []
        self.specific_bots = [str(b).lower() for b in specific_bots] if specific_bots else []

        self.pool = AccountPool()
        self.stats = RainStats()
        self.last_balances: dict[str, int] = {}  # تتبع آخر رصيد معروف لكل بوت لحساب ربح كل حقيبة بدقة
        self.claimed_packet_ids: set[str] = set()
        self.active_rain_strikes: set[str] = set()
        self.running = False

        self.socket_client: Optional[NikoSocketClient] = None
        self.socket_dispatcher: Optional[RealtimeEventDispatcher] = None
        self._socket_task: Optional[asyncio.Task[None]] = None
        self._radar_task: Optional[asyncio.Task[None]] = None
        self._smep_service: Optional[Any] = None
        self._lock = asyncio.Lock()

    async def _maybe_start_smep(self) -> None:
        """
        تشغيل محرك SMEP تلقائياً عند تفعيل mode: starlink_multiplexer في settings.yaml.
        عزل كامل: يُستخدم نطاق منافذ منفصل يبدأ من base_port + 200 (مثلاً 21100 فما فوق)
        لتجنب أي تعارض في المنافذ مع المنسق الرئيسي عند تشغيلهما بالتزامن.
        """
        if not _SMEP_AVAILABLE:
            return
        if str(get("proxies.mode", "sticky")).lower() != "starlink_multiplexer":
            return

        active_names = [c.name for c in self.pool.active_clients]
        if not active_names:
            return

        # إزاحة المنفذ +200 عن منفذ المنسق العام لتجنب Address already in use
        cfg_base = int(get("proxies.starlink_multiplexer.base_port", 20900))
        base_port = cfg_base + 200
        host = str(get("proxies.starlink_multiplexer.host", "127.0.0.1"))

        print("\n" + "─" * 66)
        print(" 🛰️  SMEP: تشغيل محرك المنافذ المحلية المعزول لصائد المطر")
        print(f"    الحسابات: {len(active_names)} | نطاق المنافذ المعزولة: {base_port+1} ← {base_port+len(active_names)}")
        print("─" * 66)

        self._smep_service = _SMEPService(
            base_port=base_port,
            num_ports=len(active_names),
            host=host,
        )
        try:
            result = await self._smep_service.initialize_and_start(bot_names=active_names)
            if result.get("status") == "active":
                bot_proxies = result.get("bot_proxies", {})
                for bot_name, proxy_url in bot_proxies.items():
                    print(f"    ✅ {bot_name:12s} → {proxy_url}")
                    client = self.pool.get_client(bot_name)
                    if client is not None:
                        client._proxy = proxy_url
                logger.info(
                    "LightningRainHunter [SMEP]: تم توزيع المنافذ المحلية بنجاح",
                    bots=len(active_names),
                )
            else:
                logger.warning("LightningRainHunter [SMEP]: تعذر بدء SMEP — استخدام الاتصال المباشر")
                self._smep_service = None
        except Exception as e:
            logger.warning("LightningRainHunter [SMEP]: خطأ في SMEP", error=str(e))
            self._smep_service = None
        print("─" * 66 + "\n")

    async def setup(self) -> bool:
        """تهيئة الأسطول والاتصالات."""
        print("\n" + "╔" + "═" * 66 + "╗")
        print("║   ⚡ Niko Lightning Rain Hunter — صائد أمطار الكوينز السريع   ║")
        print("╚" + "═" * 66 + "╝")
        print("🔍 جاري تهيئة الحسابات والجلسات المخصصة...")

        await self.pool.load(None, *self.specific_bots)
        if self.pool.active_count == 0:
            print("❌ لا توجد حسابات صالحة أو مفعّلة في accounts.json!")
            return False

        # تشغيل محرك SMEP المعزول وتوزيع المنافذ على البوتات
        await self._maybe_start_smep()

        await self.pool.open_all()
        print(f"👥 أسطول الصيد جاهز: {self.pool.active_count} بوت نشط ومستعد.")

        # استعلام أرصدة البداية لكافة الحسابات
        self.stats.start_balances = await self.fetch_fleet_balances()
        self.last_balances = dict(self.stats.start_balances)
        total_start = sum(self.stats.start_balances.values())
        print(f"💰 إجمالي رصيد البداية للأسطول: {total_start:,} Coins")

        # اختيار كشافة للسوكت
        scout = next(
            (c for c in self.pool.active_clients if c.token and c.user_id),
            self.pool.active_clients[0] if self.pool.active_clients else None
        )

        if scout and get("socket.enabled", True):
            self.socket_dispatcher = RealtimeEventDispatcher(
                on_instant_strike=self._on_rain_candidate_spotted,
            )
            self.socket_client = NikoSocketClient(
                bot_name=scout.name,
                user_id=scout.user_id,
                token=scout.token,
                device_id=getattr(scout, "device_id", "rain_hunter_scout"),
                auto_reconnect=True,
            )
            self.socket_dispatcher.attach_to_client(self.socket_client)
            print(f"📡 رادار السوكت اللحظي مرتبط بالكشافة: [{scout.name}]")

        return True

    async def fetch_fleet_balances(self) -> dict[str, int]:
        """استعلام أرصدة الكوينز لكافة الحسابات النشطة بالتوازي."""
        async def _get(client: AsyncNikoClient) -> tuple[str, int]:
            try:
                r = await asyncio.wait_for(client.get_balance(), timeout=4.0)
                if r.ok() and isinstance(r.data, dict):
                    return client.name, int(r.data.get("coinNum", 0) or 0)
            except Exception:
                pass
            return client.name, self.stats.start_balances.get(client.name, 0)

        tasks = [_get(c) for c in self.pool.active_clients]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        balances: dict[str, int] = {}
        for res in results:
            if isinstance(res, tuple):
                balances[res[0]] = res[1]
        return balances

    def _on_rain_candidate_spotted(self, candidate: RoomCandidate) -> None:
        """رد اتصال فوري من السوكت عند وصول حدث مطر."""
        top = candidate.top_packet
        if top and top.is_rain:
            # تشغيل في الخلفية فوراً دون انتظار أي نتيجة لتفادي تفويت أي مطر متزامن
            asyncio.create_task(
                self.strike_rain(candidate.room_id, top.packet_id, top.remain_time, top.amount)
            )

    async def strike_rain(
        self,
        room_id: str,
        packet_id: str,
        remain_time: float,
        total_coins: int = 0
    ) -> None:
        """
        تنفيذ الهجوم الفوري المنسق على مطر الكوينز:
        1. التحقق من عدم التكرار.
        2. دخول كافة البوتات بشكل متزامن مموه.
        3. حساب وتوليد نقرات بشرية واقعية (Human-Gaussian Click Modeling).
        4. إرسال ضربة النقر (submit_rain) بتباعد زمني ذكي micro-stagger.
        5. الخروج فوراً وتحرير الأسطول لترصد أي أمطار أخرى، مع نقل الاستعلام لمهمة خلفية منعزلة تماماً.
        """
        async with self._lock:
            if packet_id in self.claimed_packet_ids or room_id in self.active_rain_strikes:
                return
            self.claimed_packet_ids.add(packet_id)
            self.active_rain_strikes.add(room_id)

        print(f"\n🌧️ 🚨 [حدث مطر نشط] تم رصد مطر في الغرفة {room_id}!")
        print(f"   ⏱️ المدة: ~{remain_time:.1f}s | الحصيلة المتوقعة: {total_coins:,} كوينز")
        print(f"   🚀 استنفار كامل الأسطول ({self.pool.active_count} بوت)...")

        squad = list(self.pool.active_clients)
        if not squad:
            self.active_rain_strikes.discard(room_id)
            return

        # ── 1. دخول الغرفة لجميع البوتات بالتوازي مع فارق زمني طفيف ──
        async def _enter(client: AsyncNikoClient, idx: int) -> None:
            try:
                await asyncio.sleep(idx * 0.04)  # فارق 40ms بين كل حساب
                await client.enter_room(room_id)
            except Exception:
                pass

        await asyncio.gather(*[_enter(c, i) for i, c in enumerate(squad)], return_exceptions=True)

        # ── 2. محاكاة مدة النقر والانتظار حتى قرب نهاية العداد ──
        # في تطبيق أندرويد: ترسل النتيجة مع نهاية مدة المطر
        wait_s = max(0.2, min(remain_time, 14.5) - 1.2)
        print(f"   ⏳ محاكاة نقرات الأسطول البشرية داخل الغرفة لمدة {wait_s:.1f}s...")
        await asyncio.sleep(wait_s)

        # ── 3. إرسال النقرات بالتوازي مع فوارق الميكرو-ستاجر ──
        bot_clicks_sent: list[tuple[AsyncNikoClient, int]] = []

        async def _strike_bot(rank: int, client: AsyncNikoClient) -> None:
            try:
                # تباعد زمني آمن بين الحسابات لمنع التزامن الميكروي (Micro-stagger)
                stagger = calculate_rain_stagger(rank, len(squad))
                await asyncio.sleep(stagger)

                # محاكاة نقرات بشرية كاملة للحقائب:
                # إجمالي النقرات الخام 118-146، والنقرات الصحيحة validClickNum بنسبة 48%-52% (≈ 58-75 نقرة)
                raw_clicks = random.randint(118, 146)
                ratio = random.uniform(0.48, 0.52)
                valid_clicks = max(58, int(raw_clicks * ratio))

                res = await client.submit_rain(room_id, packet_id, clicks=valid_clicks)
                if res.ok():
                    print(f"   ✅ [{client.name}] تم رفع النقرات: {valid_clicks} صحيحة (إجمالي {raw_clicks})")
                    bot_clicks_sent.append((client, valid_clicks))
                    await self.stats.add_strike(client.name, 0, valid_clicks)
                else:
                    logger.warning("فشل إرسال نقرات المطر", bot=client.name, msg=res.message)
            except Exception as e:
                logger.debug("خطأ أثناء ضربة المطر للبوت", bot=client.name, error=str(e))

        await asyncio.gather(*[_strike_bot(i, c) for i, c in enumerate(squad)], return_exceptions=True)

        # ── 4. خروج نظيف وسريع للأبطال وتحرير الغرفة فوراً ──
        # لا ننتظر النتيجة هنا! نحرر الغرفة فوراً لنتمكن من رصد واقتناص أي مطر آخر بنفس اللحظة
        async def _leave(client: AsyncNikoClient) -> None:
            try:
                await client.leave_room(room_id)
            except Exception:
                pass

        await asyncio.gather(*[_leave(c) for c in squad], return_exceptions=True)
        self.active_rain_strikes.discard(room_id)
        print(f"⚡ [غرفة {room_id}] تم إرسال ضربات المطر ومغادرة الغرفة فوراً لمواصلة الرصد 🚀\n")

        # ── 5. نقل الاستعلام عن النتيجة لمهمة خلفية منفصلة تماماً (Non-blocking Task) ──
        if bot_clicks_sent:
            asyncio.create_task(
                self._background_resolve_rain(bot_clicks_sent, room_id, packet_id)
            )

    async def _background_resolve_rain(
        self,
        bot_clicks_sent: list[tuple[AsyncNikoClient, int]],
        room_id: str,
        packet_id: str,
    ) -> None:
        """
        مهمة استعلام خلفية غير معطلة:
        - تنتظر تسوية السيرفر دون إيقاف الرادار أو تعطيل دخول أمطار أخرى.
        - تطابق تطبيق الهاتف في الاستعلام الهادئ لمرة واحدة.
        - تعتمد فحص رصيد المحفظة لتأكيد أي أرباح.
        """
        try:
            await asyncio.sleep(3.5)
            total_won = 0

            async def _resolve_one(client: AsyncNikoClient, valid_clicks: int) -> None:
                nonlocal total_won
                coins_won = 0
                try:
                    r_res = await client.query_rain_result(room_id, packet_id)
                    if r_res.ok():
                        r_data = r_res.data
                        if isinstance(r_data, dict):
                            coins_won = int(r_data.get("receiveAmount") or r_data.get("amount") or 0)
                        elif isinstance(r_data, (int, float)):
                            coins_won = int(r_data)
                except Exception:
                    pass

                # فحص احتياطي في المحفظة لحساب ربح الحقيبة الحالية حصراً (Delta from last balance)
                if coins_won == 0:
                    try:
                        bal_r = await client.get_balance()
                        if bal_r.ok() and isinstance(bal_r.data, dict):
                            cur_coin = int(bal_r.data.get("coinNum", 0) or 0)
                            prev_coin = self.last_balances.get(client.name, cur_coin)
                            if cur_coin > prev_coin:
                                coins_won = cur_coin - prev_coin
                            # تحديث آخر رصيد معروف للبوت
                            self.last_balances[client.name] = cur_coin
                    except Exception:
                        pass
                else:
                    # في حال أعاد السيرفر القيمة مباشرة عبر API، نحدّث آخر رصيد معروف أيضاً
                    self.last_balances[client.name] = self.last_balances.get(client.name, 0) + coins_won

                if coins_won > 0:
                    print(f"   💰 🎉 [{client.name}] أرباح المطر في غرفة {room_id}: +{coins_won:,} Coins!")
                    await self.stats.add_strike(client.name, coins_won, valid_clicks)
                    total_won += coins_won

            await asyncio.gather(
                *[_resolve_one(c, v) for c, v in bot_clicks_sent],
                return_exceptions=True
            )

            await self.stats.record_event(total_won > 0)
            if total_won > 0:
                print(f"🎉 🌧️ [غرفة {room_id}] حصيلة المطر المسجلة: +{total_won:,} Coins للأسطول.\n")
        except Exception as e:
            logger.debug("BackgroundResolveRain: خطأ في خلفية الاستعلام", error=str(e))

    async def _run_radar_scanner(self) -> None:
        """
        رادار فحص الغرف التفرعي الصاعق (High-Speed Multi-Page Scanner):
        - يطابق المنسق العام تماماً: يمسح صفحات Popular و Explore دفعة واحدة بالتوازي عبر asyncio.gather.
        - يستعمل Semaphore لمنع استنزاف الاتصالات أثناء الفحص المتوازي السريع.
        - لا ينتظر أي نتائج، بل يطلق ضربات المطر فوراً عند رصدها.
        """
        print("⚡ انطلاق رادار صائد المطر التفرعي فائق السرعة (Popular + Explore)...")
        scout = self.pool.active_clients[0]
        scan_round = 0
        sem = asyncio.Semaphore(15)

        async def _inspect_room(rid: str) -> None:
            if not rid or rid in self.active_rain_strikes:
                return
            async with sem:
                try:
                    r = await scout.query_ongoing_packets(rid)
                    if r.ok() and isinstance(r.data, dict):
                        rain_data = r.data.get("redPacketRain")
                        if rain_data and isinstance(rain_data, dict):
                            pid = str(rain_data.get("redPacketId") or "")
                            if pid and pid not in self.claimed_packet_ids:
                                remain = float(rain_data.get("redPacketRemainTime") or 15.0)
                                amt = int(rain_data.get("redPacketAmount") or 0)
                                # إطلاق المهمة فوراً دون انتظار (Non-blocking Task)
                                asyncio.create_task(
                                    self.strike_rain(rid, pid, remain, amt)
                                )
                except Exception:
                    pass

        while self.running:
            try:
                scan_round += 1

                # تنظيف دوري لمنع تضخم الذاكرة في الجلسات الطويلة (كل 100 جولة):
                # معرفات الحقائب القديمة لم تعد ذات صلة بعد مرور 100 جولة مسح (~2.5 دقيقة).
                if scan_round % 100 == 0 and len(self.claimed_packet_ids) > 500:
                    self.claimed_packet_ids.clear()
                    logger.debug("RadarScanner: تنظيف ذاكرة claimed_packet_ids الدورية")

                # إذا حدد المستخدم غرفاً معينة:
                if self.specific_rooms:
                    tasks = [_inspect_room(rid) for rid in self.specific_rooms]
                    await asyncio.gather(*tasks, return_exceptions=True)
                    await asyncio.sleep(1.5)
                    continue

                # ── 1. جلب صفحات Popular و Explore بالتوازي (كما في المنسق العام) ──
                async def _fetch_pop(page: int) -> list[dict]:
                    try:
                        res = await scout.get_popular_rooms(page=page, page_size=20)
                        items = res.items or (res.data if isinstance(res.data, list) else [])
                        return [r for r in items if isinstance(r, dict) and r.get("hasRedPacket") and not r.get("needPassword")]
                    except Exception:
                        return []

                async def _fetch_exp(page: int) -> list[dict]:
                    try:
                        res = await scout.get_explore_rooms(page=page, page_size=20)
                        items = res.items or (res.data if isinstance(res.data, list) else [])
                        return [r for r in items if isinstance(r, dict) and r.get("hasRedPacket") and not r.get("needPassword")]
                    except Exception:
                        return []

                # مسح متوازٍ لـ 8 صفحات Popular و 2 Explore
                lobby_tasks = [
                    *[_fetch_pop(p) for p in range(1, 9)],
                    *[_fetch_exp(p) for p in range(1, 3)],
                ]
                lobby_results = await asyncio.gather(*lobby_tasks, return_exceptions=True)

                seen_rids: set[str] = set()
                target_rids: list[str] = []
                for res in lobby_results:
                    if isinstance(res, list):
                        for r in res:
                            rid = str(r.get("roomId", ""))
                            if rid and rid not in seen_rids:
                                seen_rids.add(rid)
                                target_rids.append(rid)

                if scan_round % 5 == 1:
                    now_str = datetime.now().strftime("%H:%M:%S")
                    print(f"[{now_str}] ⚡ [مسح #{scan_round}] فحص {len(target_rids)} غرفة نشطة بالتوازي...")

                # ── 2. فحص تفاصيل الحقائب في كل الغرف بالتوازي عبر Semaphore ──
                if target_rids:
                    inspect_tasks = [_inspect_room(rid) for rid in target_rids]
                    await asyncio.gather(*inspect_tasks, return_exceptions=True)

                # فاصل سريع جداً (1.5 ثانية) لملاحقة أي مطر يبدأ فوراً
                await asyncio.sleep(1.5)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("RadarScanner: خطأ عابر في المسح", error=str(e))
                await asyncio.sleep(2.0)

    async def start(self) -> None:
        """بدء الصائد المركزي وحلقات الرصد."""
        self.running = True

        # تشغيل عميل السوكت
        if self.socket_client:
            self._socket_task = asyncio.create_task(
                self.socket_client.connect(),
                name="rain-hunter-socket",
            )

        # تشغيل الرادار التفرعي
        self._radar_task = asyncio.create_task(
            self._run_radar_scanner(),
            name="rain-hunter-radar",
        )

        print("\n👀 صائد المطر نشط وجاهز — بانتظار أحداث المطر في الغرف...")
        print("💡 تم تفعيل الحماية والمسار الفوري: أي مطر ينزل سينقض عليه الأسطول خلال أجزاء من الثانية.")
        print("اضغط Ctrl+C في أي وقت للإيقاف النظيف وعرض التقرير المالي.\n")
        print("⚡ [حالة الاستعداد] جاري مراقبة الغرف بصمت دون إجهاد السيرفر...")

        try:
            pulse_count = 0
            while self.running:
                await asyncio.sleep(10.0)
                pulse_count += 1
                if pulse_count % 3 == 0:  # كل 30 ثانية
                    scout_name = self.pool.active_clients[0].name if self.pool.active_clients else "?"
                    now_str = datetime.now().strftime("%H:%M:%S")
                    print(f"[{now_str}] 📡 الرادار متيقظ | الكشافة: [{scout_name}] | الغرف المراقبة: 15 غرفة | الأرباح حتى الآن: {self.stats.total_coins_earned:,} كوينز")
        except (asyncio.CancelledError, KeyboardInterrupt):
            pass
        finally:
            await self.stop()

    async def stop(self) -> None:
        """إيقاف آمن لكافة المهام وجلب الأرصدة الختامية."""
        if not self.running:
            return
        self.running = False
        print("\n🛑 جاري إيقاف صائد المطر واستخراج أرصدة الأسطول الختامية...")

        if self._radar_task and not self._radar_task.done():
            self._radar_task.cancel()

        if self._socket_task and not self._socket_task.done():
            self._socket_task.cancel()

        if self.socket_client:
            try:
                await asyncio.wait_for(self.socket_client.disconnect(), timeout=2.0)
            except Exception:
                pass

        # جلب أرصدة النهاية قبل إغلاق الجلسات والمنافذ
        try:
            self.stats.end_balances = await asyncio.wait_for(self.fetch_fleet_balances(), timeout=4.0)
        except Exception:
            self.stats.end_balances = dict(self.stats.start_balances)

        try:
            await asyncio.wait_for(self.pool.close_all(), timeout=3.0)
        except Exception:
            pass

        # إيقاف محرك SMEP وتحرير المنافذ المحلية المعزولة
        if self._smep_service is not None:
            try:
                await asyncio.wait_for(self._smep_service.stop(), timeout=3.0)
                logger.info("LightningRainHunter [SMEP]: تم تحرير المنافذ المحلية بنجاح")
            except Exception as e:
                logger.debug("LightningRainHunter [SMEP]: خطأ عند إيقاف SMEP", error=str(e))
            self._smep_service = None

        print(self.stats.summary())
        print("✅ تم الإيقاف النظيف بنجاح.")


# ─── نقطة الدخول الرئيسية ───────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]
    rooms: list[str] = []
    bots: list[str] = []

    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--rooms", "-r"):
            i += 1
            while i < len(args) and not args[i].startswith("-"):
                rooms.append(args[i])
                i += 1
            continue
        elif arg in ("--accounts", "-a"):
            i += 1
            while i < len(args) and not args[i].startswith("-"):
                bots.append(args[i])
                i += 1
            continue
        elif arg.isdigit():
            rooms.append(arg)
        elif arg in ("--help", "-h"):
            print(__doc__)
            return
        else:
            bots.append(arg)
        i += 1

    hunter = LightningRainHunter(specific_rooms=rooms, specific_bots=bots)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    stop_requested = False

    def _sig_handler() -> None:
        nonlocal stop_requested
        if stop_requested:
            return
        stop_requested = True
        print("\n🛑 تم استلام إشارة الإيقاف (Ctrl+C)... جاري إنهاء العمليات والحسابات بنظافة...")
        # جدولة hunter.stop() داخل نفس الـ loop
        loop.create_task(hunter.stop())

    for s in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(s, _sig_handler)
        except NotImplementedError:
            pass

    try:
        ok = loop.run_until_complete(hunter.setup())
        if ok:
            loop.run_until_complete(hunter.start())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        try:
            loop.run_until_complete(hunter.stop())
        except Exception:
            pass
        # إلغاء كافة المهام المتبقية وإغلاق الـ loop بهدوء
        pending = asyncio.all_tasks(loop)
        for t in pending:
            t.cancel()
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()


if __name__ == "__main__":
    main()
